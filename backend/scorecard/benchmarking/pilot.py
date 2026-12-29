"""Private pilot verification: immutable Git source, isolated workdirs and test databases."""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[3]
PRIVATE = ROOT / ".private"
APP_FILES = tuple("benchmark/ticket_app/" + name for name in (
    "__init__.py","admin.py","configure.py","contracts.py","db.py",
    "init_db.py","main.py","money.py","schema.sql","security.py"
))
TEST_FILES = ("benchmark/__init__.py","tests/__init__.py","tests/ticket/__init__.py",
              "tests/ticket/test_live.py","tests/ticket/test_money.py","tests/ticket/test_unit.py")
RUNNER = """
import json, sys, unittest
suite = (unittest.defaultTestLoader.discover("tests/ticket",top_level_dir=".")
         if sys.argv[1]=="__full_ticket__" else unittest.defaultTestLoader.loadTestsFromName(sys.argv[1]))
result = unittest.TextTestRunner(stream=sys.stderr, verbosity=1).run(suite)
print(json.dumps({"ran":result.testsRun,"failures":len(result.failures),
                  "errors":len(result.errors),"skips":len(result.skipped),
                  "failure_text":[trace for _,trace in result.failures]}))
"""

def run(args, cwd=ROOT, env=None, timeout=120):
    return subprocess.run(args,cwd=cwd,env=env,capture_output=True,text=True,
                          encoding="utf-8",errors="replace",timeout=timeout)

def git(*args):
    result=run(["git",*args])
    if result.returncode:
        raise RuntimeError(f"Git command failed: {args[0]}: {result.stderr.strip()}")
    return result.stdout.strip()

def read_commit(commit, path):
    result=run(["git","show",f"{commit}:{path}"])
    if result.returncode:
        raise RuntimeError(f"Missing committed source: {path}. Commit the verified baseline first.")
    return result.stdout

def mutate(files, case):
    path=case["file"]
    if path not in APP_FILES:
        raise ValueError("Scenario may change only an allowlisted app source")
    old,new=case["old"],case["new"]
    if not old or old==new or files[path].count(old)!=1:
        raise ValueError(f"{case['id']}: expected exactly one mutation anchor")
    changed=dict(files)
    changed[path]=files[path].replace(old,new,1)
    patch="".join(difflib.unified_diff(
        files[path].splitlines(keepends=True),
        changed[path].splitlines(keepends=True),
        fromfile=f"a/{path}",tofile=f"b/{path}",
    ))
    return changed,patch

def password():
    p=ROOT/".env.ticket"
    if p.exists():
        for line in p.read_text(encoding="ascii").splitlines():
            if line.startswith("TICKET_DB_PASSWORD="):
                return line.split("=",1)[1]
    raise RuntimeError("Missing .env.ticket; start the local ticket PostgreSQL service first.")

@contextmanager
def case_db(secret):
    import psycopg
    from psycopg import sql
    name="scorecard_case_"+uuid.uuid4().hex[:24]
    with psycopg.connect(host="127.0.0.1",port=55433,dbname="ticket_benchmark",
                         user="ticket_local",password=secret,autocommit=True,connect_timeout=5) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            yield name
        finally:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))

def snapshot(directory, files):
    for name,content in files.items():
        path=directory/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(content,encoding="utf-8",newline="\n")

def isolated_environment(source, secret, db):
    # Do not inherit LLM credentials, cloud tokens, proxies, PYTHONPATH or arbitrary
    # application configuration. Retain only OS essentials needed by Python.
    allowed={"PATH","SYSTEMROOT","WINDIR","COMSPEC","PATHEXT","TEMP","TMP","TMPDIR",
             "SYSTEMDRIVE","HOMEDRIVE","HOMEPATH","USERPROFILE","HOME","LANG","LC_ALL"}
    env={k:v for k,v in source.items() if k.upper() in allowed}
    env.update(TICKET_DB_PASSWORD=secret,SCORECARD_CASE_DB=db,TICKET_INTEGRATION="1",
               PYTHONNOUSERSITE="1",PYTHONDONTWRITEBYTECODE="1")
    return env

def execute_case(files, test, secret):
    # Each execution gets a fresh database and an independent source directory.
    with tempfile.TemporaryDirectory(prefix="case-",dir=PRIVATE) as temp, case_db(secret) as db:
        directory=Path(temp)
        snapshot(directory,files)
        env=isolated_environment(os.environ,secret,db)
        setup=run([sys.executable,"-m","benchmark.ticket_app.init_db"],directory,env)
        if setup.returncode:
            raise RuntimeError("Isolated schema initialization failed; check local database configuration.")
        result=run([sys.executable,"-c",RUNNER,test],directory,env)
        if result.returncode:
            raise RuntimeError("Regression runner failed to execute.")
        try:
            return json.loads(result.stdout.strip().splitlines()[-1])
        except (IndexError,json.JSONDecodeError) as exc:
            raise RuntimeError("Missing structured regression result") from exc

def classify(result):
    if result["ran"]!=1 or result["errors"] or result["skips"]:
        return "invalid"
    if result["failures"]==0:
        return "pass"
    if result["failures"]==1 and result["failure_text"] and "AssertionError" in result["failure_text"][0]:
        return "assertion_failure"
    return "invalid"

def verify(commit_ref="HEAD",dry_run=False,dataset="pilot"):
    commit=git("rev-parse","--verify",f"{commit_ref}^{{commit}}")
    manifest=json.loads((PRIVATE/"dataset"/(dataset+".json")).read_text(encoding="utf-8"))
    files={path:read_commit(commit,path) for path in APP_FILES+TEST_FILES}
    if dataset in {"batch2","batch3"}:
        files["private_regression.py"]=(PRIVATE/"dataset"/"private_regression.py").read_text(encoding="utf-8")
    ids=[case["id"] for case in manifest]
    if len(ids)!=len(set(ids)):
        raise ValueError("Duplicate scenario identifier")
    prepared=[]
    for case in manifest:
        if case["kind"] not in {"defect","control"} or not case["id"].startswith("SC-") or not case["id"][3:].isdigit():
            raise ValueError("Invalid scenario metadata")
        changed,patch=mutate(files,case)
        prepared.append((case,changed,patch))
    if dry_run:
        print(f"{len(prepared)} independent Git-source mutations validated; no database tests executed.")
        return True
    secret=password()
    out=PRIVATE/"verification"/uuid.uuid4().hex
    out.mkdir(parents=True)
    results=[]
    for case,changed,patch in prepared:
        base_evidence=execute_case(files,case["test"],secret)
        variant_evidence=execute_case(changed,case["test"],secret)
        base=classify(base_evidence)
        variant=classify(variant_evidence)
        expected="assertion_failure" if case["kind"]=="defect" else "pass"
        ok=base=="pass" and variant==expected
        full_control=None
        if case["kind"]=="control" and ok:
            full_control=execute_case(changed,"__full_ticket__",secret)
            ok=full_control["ran"]>1 and not any(full_control[k] for k in ("failures","errors","skips"))
        line=files[case["file"]][:files[case["file"]].index(case["old"])].count("\n")+1
        item={"id":case["id"],"kind":case["kind"],"category":case["category"],
              "baseline_commit":commit,"file":case["file"],"line":line,
              "baseline_result":base,"variant_result":variant,"verified":ok,
              "test":case["test"],"baseline_evidence":base_evidence,
              "variant_evidence":variant_evidence,"full_control_suite":full_control,
              "patch_sha256":hashlib.sha256(patch.encode()).hexdigest()}
        (out/(case["id"]+".diff")).write_text(patch,encoding="utf-8",newline="\n")
        results.append(item)
        print(f"{case['id']}: baseline={base}, variant={variant}, {'VERIFIED' if ok else 'NOT VERIFIED'}",flush=True)
    (out/"verification.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
    print(f"Verified {sum(r['verified'] for r in results)}/{len(results)}. Private report: {out.relative_to(ROOT)}")
    return all(r["verified"] for r in results)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline",default="HEAD")
    parser.add_argument("--dataset",choices=("pilot","batch2","batch3"),default="pilot")
    parser.add_argument("--dry-run",action="store_true")
    parser.add_argument("--local-only",action="store_true",help="Required acknowledgement for database execution")
    args=parser.parse_args()
    if not args.dry_run and not args.local_only:
        parser.error("Use --local-only to verify against isolated synthetic databases")
    raise SystemExit(0 if verify(args.baseline,args.dry_run,args.dataset) else 1)

if __name__=="__main__":
    main()
