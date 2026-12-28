"""Budgeted, resumable, sequential reviewer experiments. No automatic retry of ambiguous calls."""
import argparse
from collections import Counter
import json
import os
import re
import time
from pathlib import Path
from backend.scorecard.benchmarking.pilot import PRIVATE, git
from backend.scorecard.reviewers.context import build_input
from backend.scorecard.reviewers.contracts import ReviewResult
from backend.scorecard.reviewers.gemini import ReviewError
from backend.scorecard.reviewers.registry import OPTIONS, NAMES, adapter, get_key, validate_model
from backend.scorecard.evaluation.cli import evaluate_run
from .ledger import Ledger

def ledger():
    directory=PRIVATE/"orchestration"
    directory.mkdir(parents=True,exist_ok=True)
    return Ledger(directory/"runs.sqlite3")

def make_specs(cases,conditions,repeats,model,baseline,provider='gemini'):
    specs=[]
    for case in cases:
        for condition in conditions:
            inp=build_input(case,baseline,condition)
            for repetition in range(1,repeats+1):
                specs.append({"provider":provider,"model":model,"benchmark_id":case,"condition":condition,
                    "baseline_commit":inp.baseline_commit,"input_sha256":inp.input_sha256,"repetition":repetition})
    return specs

def receipts():
    rows=[]
    for path in sorted((PRIVATE/"reviewer_runs").glob("*.json"),key=lambda p:p.stat().st_mtime):
        result=ReviewResult.model_validate_json(path.read_text(encoding="utf-8"))
        if result.source=="live_api" and result.reviewer in NAMES.values():
            rows.append(result)
    return rows

def same(spec,result):
    return result.reviewer==NAMES[spec.get("provider","gemini")] and all(getattr(result,k)==spec[k] for k in ("model","benchmark_id","condition","baseline_commit","input_sha256"))

def adopt_receipts(db,name):
    existing=receipts()
    for job in db.jobs(name):
        if job["state"]!="pending": continue
        spec=json.loads(job["spec"])
        for item in existing:
            if same(spec,item) and db.adopt(job["job_key"],item.run_id,item.model_version):
                break

def save_receipt(result):
    root=PRIVATE/"reviewer_runs";root.mkdir(parents=True,exist_ok=True)
    dest=root/(result.run_id+".json")
    tmp=dest.with_suffix(".tmp")
    with tmp.open("x",encoding="utf-8") as f:
        f.write(result.model_dump_json(indent=2));f.flush();os.fsync(f.fileno())
    if dest.exists(): raise ValueError("Duplicate result ID")
    tmp.replace(dest)

def status(db,name):
    exp=db.experiment(name);jobs=db.jobs(name);counts=Counter(j["state"] for j in jobs)
    print(f"{name}: {counts['succeeded']}/{len(jobs)} completed; {exp['spent_calls']}/{exp['max_calls']} API attempts used")
    print("States:",dict(counts))
    for j in jobs:
        if j["state"] not in ("pending","succeeded"):
            spec=json.loads(j["spec"])
            print(f"  {spec['benchmark_id']} {spec['condition']} repeat={spec['repetition']}: {j['state']} | {j['job_key']} | {j['error']}")
    return counts

def pace_after_success(db,name,seconds):
    """Sleep only when another request is eligible and budget remains."""
    exp=db.experiment(name)
    if exp["spent_calls"]>=exp["max_calls"]: return
    if not any(j["state"] in ("pending","rate_limited") for j in db.jobs(name)): return
    if seconds>1: print(f"Request pacing: waiting {seconds} seconds...",flush=True)
    time.sleep(seconds)

def run_experiment(db,name,confirm_live,pace_seconds=1):
    if not 1<=pace_seconds<=600: raise ValueError("Pacing must be 1–600 seconds")
    if not confirm_live: raise ValueError("Live calls require --confirm-live")
    adopt_receipts(db,name)
    exp=db.experiment(name);conf=json.loads(exp["config"])
    status(db,name)
    jobs=db.jobs(name)
    cooldown=max((j["next_eligible"] for j in jobs if j["state"]=="rate_limited"),default=0)
    if cooldown>time.time():
        print(f"Provider cooldown: wait {int(cooldown-time.time())+1} seconds before resuming.")
        return
    if exp["spent_calls"]>=exp["max_calls"] or not any(j["state"] in ("pending","rate_limited") for j in jobs):
        return
    provider=conf.get("provider","gemini")
    reviewer=adapter(provider,get_key(provider),conf["model"])
    versions={j["model_version"] for j in jobs if j["state"]=="succeeded" and j["model_version"]}
    if len(versions)>1: raise ValueError("Model version drift detected; stop and separate experiments")
    for j in jobs:
        if j["state"] not in ("pending","rate_limited"): continue
        spec=json.loads(j["spec"])
        inp=build_input(spec["benchmark_id"],spec["baseline_commit"],spec["condition"])
        if inp.input_sha256!=spec["input_sha256"]: raise ValueError("Review input changed since plan creation")
        attempt=db.claim(name,j["job_key"])
        if not attempt: continue
        print(f"Reviewing {spec['benchmark_id']} / {spec['condition']} / repeat {spec['repetition']}...",flush=True)
        try:
            result=reviewer.review(inp)
            save_receipt(result)
            db.finish(attempt,"succeeded",result.run_id,result.model_version)
        except ReviewError as exc:
            if exc.status_code==429:
                wait=max(30,exc.retry_after or 60)
                db.finish(attempt,"rate_limited",error=str(exc),retry_after=wait)
                print(f"Rate limited; pause at least {wait} seconds before resuming.")
            elif exc.status_code in (400,401,403,404):
                db.finish(attempt,"failed",error=str(exc))
                print(str(exc))
            else:
                db.finish(attempt,"uncertain",error=str(exc))
                print("Request outcome uncertain; no automatic retry.")
            break
        except KeyboardInterrupt:
            db.finish(attempt,"uncertain",error="interrupted")
            raise
        except Exception:
            # The provider may have processed a call even if local receipt persistence failed.
            db.finish(attempt,"uncertain",error="local result persistence error")
            raise
        if result.model_version and versions and result.model_version not in versions:
            print("Model version changed. Receipt retained but experiment paused; never pool versions.")
            break
        if result.model_version: versions.add(result.model_version)
        try:
            score=evaluate_run(result.run_id,spec["baseline_commit"])
            print(f"  findings={len(result.findings)} | latency={result.latency_ms} ms | tokens={result.total_tokens} | finalized={score['finalized']}",flush=True)
        except Exception:
            print("  Review saved; evaluation needs separate inspection.")
        pace_after_success(db,name,pace_seconds)
    status(db,name)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    plan=sub.add_parser("plan")
    plan.add_argument("--name",required=True);plan.add_argument("--model",required=True)
    plan.add_argument("--provider",choices=OPTIONS,default="gemini")
    plan.add_argument("--cases",required=True,help="Comma-separated scenario IDs, or all")
    plan.add_argument("--conditions",default="A")
    plan.add_argument("--repeats",type=int,default=1);plan.add_argument("--max-calls",type=int,required=True)
    plan.add_argument("--baseline",default="ticket-baseline-v0.4")
    for name in ("run","status","recover","extend","retry"):
        s=sub.add_parser(name);s.add_argument("--name",required=True)
        if name=="run":
            s.add_argument("--confirm-live",action="store_true")
            s.add_argument("--pace-seconds",type=int,default=1,help="Wait between successful calls (1–600 seconds)")
        if name=="recover": s.add_argument("--confirm-process-stopped",action="store_true")
        if name=="extend": s.add_argument("--max-calls",type=int,required=True)
        if name=="retry":
            s.add_argument("--job-key",required=True);s.add_argument("--acknowledge-possible-duplicate-charge",action="store_true")
    args=p.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}",args.name):p.error("Invalid experiment name")
    db=ledger()
    try:
        if args.command=="plan":
            cases=[f"SC-{i:03}" for i in range(1,41)] if args.cases=="all" else args.cases.split(",")
            conditions=args.conditions.split(",")
            if len(cases)!=len(set(cases)) or len(conditions)!=len(set(conditions)) or not all(c in "ABC" and len(c)==1 for c in conditions):
                p.error("Duplicate or invalid scenarios/context conditions")
            if not 1<=args.repeats<=10 or not 1<=args.max_calls<=2000:p.error("Invalid repeats or request budget")
            commit=git("rev-parse","--verify",f"{args.baseline}^{{commit}}")
            model=validate_model(args.provider,args.model)
            specs=make_specs(cases,conditions,args.repeats,model,commit,args.provider)
            conf={"model":model,"baseline":commit,"cases":cases,"conditions":conditions,"repeats":args.repeats}
            if args.provider!="gemini": conf["provider"]=args.provider
            db.plan(args.name,conf,specs,args.max_calls);adopt_receipts(db,args.name);status(db,args.name)
        elif args.command=="run":run_experiment(db,args.name,args.confirm_live,args.pace_seconds)
        elif args.command=="status":status(db,args.name)
        elif args.command=="extend":db.extend(args.name,args.max_calls);status(db,args.name)
        elif args.command=="recover":
            if not args.confirm_process_stopped:p.error("Confirm original process has stopped before recovery")
            print("Interrupted attempts marked uncertain:",db.recover(args.name));status(db,args.name)
        elif args.command=="retry":
            if not args.acknowledge_possible_duplicate_charge:p.error("Retry can duplicate provider charges")
            db.retry_uncertain(args.name,args.job_key);status(db,args.name)
    finally: db.close()

if __name__=="__main__":
    main()
