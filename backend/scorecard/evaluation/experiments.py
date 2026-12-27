"""Compare only matched scenario/repetition slots from an explicitly named experiment."""
import argparse
from collections import defaultdict
import csv
from itertools import combinations
import json
from pathlib import Path
import random
from statistics import mean
from backend.scorecard.benchmarking.pilot import PRIVATE,ROOT
from backend.scorecard.orchestration.ledger import Ledger
from .cli import evaluate_run
from .summary import aggregate

def interval(values):
    if not values: return None
    values=sorted(values)
    return [values[int(.025*(len(values)-1))],values[int(.975*(len(values)-1))]]

def matched_slots(records,conditions):
    by_slot=defaultdict(dict)
    for row in records:
        slot=(row["benchmark_id"],row["repetition"])
        if row["condition"] in by_slot[slot]: raise ValueError("Duplicate scenario/repetition/condition")
        by_slot[slot][row["condition"]]=row
    return {slot:rows for slot,rows in by_slot.items()
            if set(rows)==set(conditions) and all(r.get("finalized") for r in rows.values())}

def consistency(rows):
    by_case=defaultdict(list)
    for row in rows:
        if row["kind"]=="defect":
            by_case[row["benchmark_id"]].append(bool(row["tp"]))
    eligible=[v for v in by_case.values() if len(v)>=2]
    agreements=[mean(a==b for a,b in combinations(v,2)) for v in eligible]
    return {"cases_with_multiple_repetitions":len(eligible),
            "mean_pairwise_detection_agreement":mean(agreements) if agreements else None,
            "all_repetitions_agree_rate":mean(len(set(v))==1 for v in eligible) if eligible else None,
            "always_detected_rate":mean(all(v) for v in eligible) if eligible else None}

def bootstrap(slots,conditions,draws=5000,seed=20261226):
    # Cluster on scenario to preserve repeated observations and paired conditions.
    per_case=defaultdict(lambda:defaultdict(list))
    for (case,_rep),rows in slots.items():
        if all(row["kind"]=="defect" for row in rows.values()):
            for c in conditions: per_case[case][c].append(rows[c]["tp"])
    cases=sorted(per_case)
    if len(cases)<2:
        return {"defective_case_clusters":len(cases),"intervals":None,"paired_changes":{}}
    rng=random.Random(seed);samples={c:[] for c in conditions}
    pairs=list(combinations(conditions,2))
    differences={f"{b}-{a}":[] for a,b in pairs}
    point={c:mean(mean(per_case[k][c]) for k in cases) for c in conditions}
    for _ in range(draws):
        picks=rng.choices(cases,k=len(cases))
        rates={c:mean(mean(per_case[k][c]) for k in picks) for c in conditions}
        for c in conditions:samples[c].append(rates[c])
        for a,b in pairs:differences[f"{b}-{a}"].append(rates[b]-rates[a])
    return {"defective_case_clusters":len(cases),
            "intervals":{c:{"case_mean_detection_rate":point[c],"bootstrap_95_ci":interval(samples[c])} for c in conditions},
            "paired_changes":{f"{b}-{a}":{"difference":point[b]-point[a],"bootstrap_95_ci":interval(differences[f"{b}-{a}"])} for a,b in pairs},
            "method":"Scenario-cluster percentile bootstrap, paired resampling; exploratory synthetic dataset; small cluster count.",
            "draws":draws,"seed":seed}

def compare(records,conditions,planned_jobs):
    finalized=[r for r in records if r.get("finalized")]
    stamps={(r["reviewer"],r["model"],r["model_version"],r["source"]) for r in records}
    if len(stamps)>1:raise ValueError("Experiment has mixed model versions or provenance")
    if any(r["source"]!="live_api" for r in records):raise ValueError("Only genuine live API runs are admitted")
    slots=matched_slots(records,conditions)
    matched_rows=[r for values in slots.values() for r in values.values()]
    output={}
    for cond in conditions:
        group=[r for r in matched_rows if r["condition"]==cond]
        summary=aggregate(group)
        if summary:
            output[cond]={**summary[0],"consistency":consistency(group)}
    return {"planned_jobs":planned_jobs,"completed_jobs":len(records),"finalized_jobs":len(finalized),
            "matched_slots":len(slots),"matched_reviews":len(matched_rows),
            "excluded_completed_reviews":len(records)-len(matched_rows),
            "complete":len(matched_rows)==planned_jobs,
            "conditions":output,"uncertainty":bootstrap(slots,conditions),
            "note":"Only the same scenario/repetition slots across each selected condition are compared; pending or missing slots are excluded from all conditions."}

def report_experiment(name):
    db=Ledger(PRIVATE/"orchestration"/"runs.sqlite3")
    try:
        exp=db.experiment(name);jobs=db.jobs(name)
    finally:db.close()
    config=json.loads(exp["config"])
    records=[]
    for job in jobs:
        if job["state"]!="succeeded":continue
        spec=json.loads(job["spec"])
        row=evaluate_run(job["result_id"],config["baseline"])
        if row["benchmark_id"]!=spec["benchmark_id"] or row["condition"]!=spec["condition"]:
            raise ValueError("Ledger and receipt identity mismatch")
        records.append({**row,"repetition":spec["repetition"]})
    data=compare(records,config["conditions"],len(jobs))
    data.update(experiment=name,baseline_commit=config["baseline"],api_attempts=exp["spent_calls"],
                cases=len(config["cases"]),repeats=config["repeats"])
    out=ROOT/"reports";out.mkdir(exist_ok=True)
    dest=out/f"{name}-comparison.json"
    dest.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
    csv_path=out/f"{name}-comparison.csv"
    with csv_path.open("w",newline="",encoding="utf-8") as f:
        fields=["condition","runs","tp","fp","fn","precision","recall","f1","clean_false_alarm_rate",
                "average_latency_ms","total_observed_tokens","mean_pairwise_detection_agreement"]
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
        for condition,row in data["conditions"].items():
            writer.writerow({"condition":condition,"runs":row["finalized_runs"],**row["micro"],
                "clean_false_alarm_rate":row["clean_false_alarm_rate"],"average_latency_ms":row["average_latency_ms"],
                "total_observed_tokens":row["total_observed_tokens"],
                "mean_pairwise_detection_agreement":row["consistency"]["mean_pairwise_detection_agreement"]})
    print(f"{name}: {data['completed_jobs']}/{len(jobs)} completed, {data['finalized_jobs']} finalized, {data['matched_reviews']} matched")
    for c,row in data["conditions"].items():
        print(f"{c}: {row['micro']} | clean false alarms {row['clean_false_alarm_rate']} | consistency {row['consistency']['mean_pairwise_detection_agreement']}")
    print(f"Reports: {dest.relative_to(ROOT)} and {csv_path.relative_to(ROOT)}")
    if not data["complete"]:print("INCOMPLETE: report is provisional; missing/pending slots excluded.")
    return data

if __name__=="__main__":
    import re
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--name",required=True)
    args=p.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}",args.name):p.error("Invalid experiment name")
    report_experiment(args.name)
