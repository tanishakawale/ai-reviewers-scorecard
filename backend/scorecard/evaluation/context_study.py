"""Strict comparison of matched, repeated context experiments; no live calls."""
import argparse
import csv
import json
import re
from itertools import product
from backend.scorecard.benchmarking.pilot import ROOT, PRIVATE
from backend.scorecard.orchestration.ledger import Ledger
from .leaderboard import load_group
from .experiments import compare

CASES = {"SC-001","SC-008","SC-002","SC-009","SC-007","SC-013","SC-005","SC-006"}
CONDITIONS = ("A","B","C")
REPEATS = (1,2,3)

def build_study(groups):
    if len(groups)!=3:
        raise ValueError("Exactly three distinct model experiments required")
    expected=set(product(CASES,CONDITIONS,REPEATS))
    inputs=None; labels=None; baselines=set(); identities=set(); receipts=set(); models=[]
    for name,rows in groups.items():
        slots={(r["benchmark_id"],r["condition"],r["repetition"]):r for r in rows}
        if len(rows)!=72 or set(slots)!=expected:
            raise ValueError(f"{name}: expected all 72 unique scenario/context/repeat slots")
        if any(r["source"]!="live_api" or not r["finalized"] for r in rows):
            raise ValueError(f"{name}: all reviews must be finalized live API results")
        stamp={(r["reviewer"],r["model"],r["model_version"]) for r in rows}
        if len(stamp)!=1:
            raise ValueError(f"{name}: mixed model identities")
        reviewer,model,version=next(iter(stamp))
        if (reviewer,model) in identities:
            raise ValueError("Duplicate reviewer/model configuration")
        identities.add((reviewer,model))
        baselines.update(r["baseline_commit"] for r in rows)
        current={}; kinds={}
        for r in rows:
            if r["run_id"] in receipts:
                raise ValueError("Duplicate review receipt across slots")
            receipts.add(r["run_id"])
            key=(r["benchmark_id"],r["condition"])
            if key in current and current[key]!=r["input_sha256"]:
                raise ValueError("Repeat input changed")
            current[key]=r["input_sha256"]
            label=(r["kind"],r["category"])
            if r["benchmark_id"] in kinds and kinds[r["benchmark_id"]]!=label:
                raise ValueError("Inconsistent case labels")
            kinds[r["benchmark_id"]]=label
            if r["kind"] not in ("defect","control") or r["tp"]+r["fn"]!=int(r["kind"]=="defect"):
                raise ValueError("Inconsistent defect counts")
        if sum(k[0]=="defect" for k in kinds.values())!=6:
            raise ValueError("Expected six defects and two clean controls")
        if inputs is None: inputs=current;labels=kinds
        if current!=inputs or kinds!=labels:
            raise ValueError("Reviewer inputs or case labels differ across experiments")
        summary=compare(rows,CONDITIONS,72)
        if not summary["complete"]:
            raise ValueError("Unmatched or incomplete comparison")
        models.append({"experiment":name,"reviewer":reviewer,"model":model,"model_version":version,
                       "conditions":summary["conditions"],"uncertainty":summary["uncertainty"]})
    if len(baselines)!=1:
        raise ValueError("Different benchmark baselines")
    return {"schema_version":1,"baseline_commit":next(iter(baselines)),
            "reviews":216,"scenarios":8,"defective_scenarios":6,"clean_controls":2,
            "repeats":3,"conditions":list(CONDITIONS),"models":models,
            "limitations":"Exploratory results on eight synthetic scenarios, six defect clusters and two controls. Repeated observations are not independent cases. Condition A repeat 1 overlaps the full benchmark. Detection agreement is not agreement on wording, severity or all findings. Context conditions have unequal token counts; model versions and serving infrastructure may differ. Adjudication includes AI-assisted human decisions. Unknown costs are not zero."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--experiments",nargs=3,required=True)
    args=p.parse_args()
    if len(set(args.experiments))!=3 or any(not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",x) for x in args.experiments):
        p.error("Invalid or duplicate experiment names")
    db=Ledger(PRIVATE/"orchestration"/"runs.sqlite3")
    try: data=build_study({n:load_group(db,n) for n in args.experiments})
    finally: db.close()
    output=ROOT/"reports";output.mkdir(exist_ok=True)
    (output/"context-study.json").write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
    with (output/"context-study.csv").open("w",encoding="utf-8",newline="") as f:
        cols=["model","condition","runs","tp","fp","fn","precision","recall","f1","clean_false_alarm_rate",
              "mean_pairwise_detection_agreement","average_latency_ms","median_latency_ms","p95_latency_ms","total_observed_tokens","cost_known_runs","total_known_cost_usd"]
        writer=csv.DictWriter(f,fieldnames=cols);writer.writeheader()
        for m in data["models"]:
            for condition,row in m["conditions"].items():
                flat={"model":m["model"],**row,**row["micro"],**row["consistency"],"condition":condition,
                      "runs":row["finalized_runs"]}
                writer.writerow({c:flat[c] for c in cols})
    print("216 matched finalized reviews, 3 models, 8 scenarios, 3 repeats")
    print("Saved reports/context-study.json and reports/context-study.csv")
if __name__=="__main__": main()
