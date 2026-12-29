"""Local release preflight. Heuristic scanning, not proof that a repository is secret-free."""
import csv
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import subprocess
from backend.scorecard.benchmarking.pilot import ROOT

SECRET_PATTERNS = {
    "Google API key": rb"AIza[0-9A-Za-z_-]{35}",
    "Groq API key": rb"gsk_[0-9A-Za-z]{35,}",
    "OpenRouter API key": rb"sk-or-v1-[0-9a-fA-F]{48,}",
    "OpenAI API key": rb"sk-(?:proj-)?[A-Za-z0-9_-]{40,}",
    "GitHub token": rb"(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})",
    "private key": rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
}
PRIVATE_FIELDS = {"run_id","provider_response_id","input_sha256","findings","decisions","suggested_fix",
                  "ground_truth","prompt","diff","api_key","password","raw_response","benchmark_id"}
REQUIRED_REPORTS=("dataset_verification.json","leaderboard.json","context-study.json",
                  "gemini-full-A-comparison.json","gptoss-full-A-comparison.json","qwen-full-A-comparison.json",
                  "gemini-context-repeat3-comparison.json","gptoss-context-repeat3-comparison.json","qwen-context-repeat3-comparison.json")
def git(*args, root=ROOT):
    p=subprocess.run(["git",*args],cwd=root,capture_output=True,timeout=90)
    if p.returncode: raise RuntimeError(f"Git preflight failed: {args[0]}")
    return p.stdout

def forbidden_path(value):
    parts=PurePosixPath(value.replace("\\","/")).parts
    for name in parts:
        low=name.lower()
        if low in (".private",".venv","node_modules",".npm-cache") or (low.startswith(".env") and low!=".env.example"):
            return True
    return False

def secret_types(data, secrets=()):
    hits=[label for label,pattern in SECRET_PATTERNS.items() if re.search(pattern,data)]
    if any(secret in data for secret in secrets): hits.append("known local secret")
    return hits

def local_secrets(root):
    secrets=[]
    for key in ("GEMINI_API_KEY","GROQ_API_KEY","OPENROUTER_API_KEY","TICKET_DB_PASSWORD"):
        value=os.getenv(key,"").strip()
        if len(value)>=16: secrets.append(value.encode())
    for path in (root/".env",root/".env.ticket"):
        if path.is_file():
            for line in path.read_text(encoding="utf-8-sig",errors="replace").splitlines():
                key,sep,value=line.partition("=")
                if sep and key.strip() in ("GEMINI_API_KEY","GROQ_API_KEY","OPENROUTER_API_KEY","TICKET_DB_PASSWORD"):
                    value=value.strip().strip("'\"")
                    if len(value)>=16: secrets.append(value.encode())
    return secrets

def private_fields(value):
    if isinstance(value,dict):
        found=PRIVATE_FIELDS.intersection(value)
        for item in value.values():found.update(private_fields(item))
        return found
    if isinstance(value,list):
        found=set()
        for item in value:found.update(private_fields(item))
        return found
    return set()

def preflight(root=ROOT):
    errors=[]; secrets=local_secrets(root)
    paths=[p.decode("utf-8",errors="replace") for p in git("ls-files","-z",root=root).split(b"\0") if p]
    for path in paths:
        if forbidden_path(path): errors.append("Tracked private path: "+path)
        source=root/path
        if source.is_symlink() or not source.resolve().is_relative_to(root.resolve()):
            errors.append("Tracked file resolves outside repository: "+path);continue
        # Inspect staged index as well as the working copy. Never emit secret values.
        versions=[("index",git("show",":"+path,root=root))]
        if source.is_file(): versions.append(("working",source.read_bytes()))
        for label,data in versions:
            for kind in secret_types(data,secrets):errors.append(f"{label}: {path}: {kind}")
            if path.startswith("reports/"):
                try:
                    if path.endswith(".json"): found=private_fields(json.loads(data))
                    elif path.endswith(".csv"):
                        found=PRIVATE_FIELDS.intersection(next(csv.reader(data.decode("utf-8-sig").splitlines()),[]))
                    else: found=set()
                    if found:errors.append(f"{label}: {path}: private report fields")
                except (ValueError,UnicodeError):errors.append(f"{label}: {path}: invalid report")
    history=git("log","--all","--format=","--name-only","-z",root=root)
    for raw in set(history.split(b"\0")):
        path=raw.decode("utf-8",errors="replace").strip()
        if path and forbidden_path(path): errors.append("Private path in Git history: "+path)
    for kind in secret_types(git("log","--all","-p","--format=","--no-ext-diff","--no-textconv",root=root),secrets):
        errors.append("Git history: "+kind)
    for path in (".private/probe",".env",".env.ticket",".venv/probe","frontend/node_modules/probe"):
        result=subprocess.run(["git","check-ignore","--no-index","-q",path],cwd=root,capture_output=True)
        if result.returncode!=0:errors.append("Missing ignore rule: "+path)
    return sorted(set(errors))

def reproducibility(root=ROOT):
    reports={}
    for name in REQUIRED_REPORTS:
        path=root/"reports"/name
        if not path.is_file():raise ValueError("Missing aggregate report: "+name)
        reports[name]=hashlib.sha256(path.read_bytes()).hexdigest()
    baseline=git("rev-parse","--verify","ticket-baseline-v0.4^{commit}",root=root).decode().strip()
    for name in REQUIRED_REPORTS:
        data=json.loads((root/"reports"/name).read_text(encoding="utf-8"))
        if data.get("baseline_commit")!=baseline:
            raise ValueError("Report baseline mismatch: "+name)
    dependencies={}
    for package in ("fastapi","uvicorn","httpx","pydantic","pytest","hypothesis","psycopg","psycopg-binary"):
        try:dependencies[package]=importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:dependencies[package]=None
    lock=root/"frontend"/"package-lock.json"
    return {"schema_version":1,"baseline_commit":baseline,"source_commit_before_manifest":git("rev-parse","HEAD",root=root).decode().strip(),
        "python":platform.python_version(),"platform":platform.system(),"dependencies":dependencies,
        "frontend_lock_sha256":hashlib.sha256(lock.read_bytes()).hexdigest(),"aggregate_report_sha256":reports,
        "note":"Records installed versions and file digests, not a fully pinned cross-platform environment or a signed attestation. Private benchmark inputs and receipts are not included."}

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--manifest",action="store_true")
    args=p.parse_args()
    issues=preflight()
    if issues:
        for i in issues:print("FAIL:",i)
        raise SystemExit(1)
    print("PASS: tracked paths, staged and working content, local secret patterns, Git history patches, report fields and ignore rules")
    if args.manifest:
        manifest=reproducibility()
        (ROOT/"reports"/"reproducibility.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
        print("Saved reports/reproducibility.json")
if __name__=="__main__":main()
