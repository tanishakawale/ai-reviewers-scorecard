"""Generate a paired, sanitized multi-model comparison from finalized live receipts."""
import argparse
import csv
import json
import random
import re
from itertools import combinations
from statistics import mean
from backend.scorecard.benchmarking.pilot import PRIVATE, ROOT
from backend.scorecard.orchestration.ledger import Ledger
from backend.scorecard.reviewers.contracts import ReviewResult
from .cli import evaluate_run, load_run
from .summary import aggregate
from .engine import metrics
from .experiments import interval

def make_leaderboard(groups, draws=3000, seed=20261228):
    """groups: experiment name -> rows with verified input hash and repetition."""
    if len(groups)<2: raise ValueError("At least two distinct model experiments required")
    paired={}
    identities=set(); baselines=set(); results=[]; refs=None; hashes=None; kinds=None
    expected={f"SC-{i:03}" for i in range(1,41)}
    for name,rows in groups.items():
        if len(rows)!=40 or {r["benchmark_id"] for r in rows}!=expected:
            raise ValueError(f"{name}: all 40 distinct scenarios are required")
        if any(not r["finalized"] or r["source"]!="live_api" or r["condition"]!="A" or r["repetition"]!=1 for r in rows):
            raise ValueError(f"{name}: finalized live condition A repeat 1 only")
        versions={(r["reviewer"],r["model"],r["model_version"]) for r in rows}
        if len(versions)!=1: raise ValueError(f"{name}: mixed model identities")
        identity=next(iter(versions))
        if (identity[0],identity[1]) in identities: raise ValueError("Duplicate reviewer/model")
        identities.add((identity[0],identity[1]))
        baselines.update(r["baseline_commit"] for r in rows)
        by_case={r["benchmark_id"]:r for r in rows}
        current={k:r["input_sha256"] for k,r in by_case.items()}
        classes={k:(r["kind"],r["category"]) for k,r in by_case.items()}
        if hashes is None: hashes=current; kinds=classes
        if current!=hashes or classes!=kinds: raise ValueError("Input hashes or labels differ across experiments")
        if any(r["tp"]+r["fn"]!=int(r["kind"]=="defect") for r in rows):
            raise ValueError("Inconsistent defect counts")
        paired[name]=by_case
        entry=aggregate(rows)[0]
        if entry["clean_runs"]!=10 or sum(c["runs"] for c in entry["categories"].values())!=30:
            raise ValueError("Expected 30 defects and 10 clean controls")
        if len(entry["categories"])!=6 or any(c["runs"]!=5 for c in entry["categories"].values()):
            raise ValueError("Expected six categories of five defects")
        results.append({"experiment":name,**entry})
    if len(baselines)!=1: raise ValueError("Baseline commits differ")
    defective=sorted(k for k,v in kinds.items() if v[0]=="defect")
    controls=sorted(k for k,v in kinds.items() if v[0]=="control")
    rng=random.Random(seed)
    names=list(groups); f1={n:[] for n in names}; recall={n:[] for n in names}
    pairs=list(combinations(names,2))
    diffs={p:[] for p in pairs}
    for _ in range(draws):
        picks=rng.choices(defective,k=len(defective))+rng.choices(controls,k=len(controls))
        sample={}
        for n,rows in paired.items():
            vals=metrics(**{k:sum(rows[c][k] for c in picks) for k in ("tp","fp","fn")})
            f1[n].append(vals["f1"]);recall[n].append(vals["recall"]);sample[n]=vals["f1"]
        for a,b in pairs:diffs[(a,b)].append(sample[b]-sample[a])
    for entry in results:
        n=entry["experiment"];entry["f1_ci95"]=interval(f1[n]);entry["recall_ci95"]=interval(recall[n])
    results.sort(key=lambda r:(-r["micro"]["f1"],r["experiment"]))
    return {"schema_version":1,"baseline_commit":next(iter(baselines)),"condition":"A",
        "scenarios":40,"defective_scenarios":30,"clean_controls":10,"repeats":1,
        "reviews":40*len(results),"models":results,
        "paired_f1_differences":[{"first":a,"second":b,
            "difference":next(r["micro"]["f1"] for r in results if r["experiment"]==b)-next(r["micro"]["f1"] for r in results if r["experiment"]==a),
            "ci95":interval(diffs[(a,b)])} for a,b in pairs],
        "method":"Paired stratified scenario bootstrap, preserving 30 defects and 10 controls.",
        "draws":draws,"seed":seed,
        "limitations":"Synthetic single-application benchmark; one repeat per model in A. Intervals represent scenario sampling, not model-repeat variability. Model IDs and serving configurations are not guaranteed frozen weights. Adjudication includes AI-assisted human decisions. Latency represents successful requests only; cost is unknown unless observed."}

def load_group(db,name):
    exp=db.experiment(name);conf=json.loads(exp["config"]);jobs=db.jobs(name)
    rows=[]
    for job in jobs:
        if job["state"]!="succeeded": raise ValueError(f"{name}: incomplete jobs")
        spec=json.loads(job["spec"]);r=load_run(job["result_id"])
        if any(getattr(r,k)!=spec[k] for k in ("benchmark_id","condition","baseline_commit","input_sha256","model")):
            raise ValueError(f"{name}: ledger/receipt mismatch")
        from backend.scorecard.reviewers.registry import NAMES
        if r.reviewer!=NAMES[spec.get("provider","gemini")]:
            raise ValueError("Provider mismatch")
        row=evaluate_run(r.run_id,conf["baseline"])
        rows.append({**row,"input_sha256":r.input_sha256,"repetition":spec["repetition"]})
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--experiments",nargs="+",required=True)
    args=p.parse_args()
    if len(set(args.experiments))!=len(args.experiments) or any(not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",n) for n in args.experiments):
        p.error("Invalid or duplicate experiment names")
    db=Ledger(PRIVATE/"orchestration"/"runs.sqlite3")
    try: data=make_leaderboard({n:load_group(db,n) for n in args.experiments})
    finally:db.close()
    out=ROOT/"reports";out.mkdir(exist_ok=True)
    (out/"leaderboard.json").write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
    with (out/"leaderboard.csv").open("w",encoding="utf-8",newline="") as f:
        columns=["experiment","reviewer","model","tp","fp","fn","precision","recall","f1","clean_false_alarm_rate","average_latency_ms","median_latency_ms","p95_latency_ms","total_observed_tokens","cost_known_runs","total_known_cost_usd"]
        writer=csv.DictWriter(f,fieldnames=columns);writer.writeheader()
        for row in data["models"]:
            flat={**row,**row["micro"]};writer.writerow({k:flat[k] for k in columns})
    print(f"Matched {data['reviews']} live reviews across {data['scenarios']} scenarios")
    for row in data["models"]: print(row["model"],row["micro"],"F1 CI",row["f1_ci95"])
    print("Saved reports/leaderboard.json and reports/leaderboard.csv")
if __name__=="__main__": main()
