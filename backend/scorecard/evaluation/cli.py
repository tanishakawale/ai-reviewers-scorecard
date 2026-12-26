"""Evaluate local review receipts, retain human decisions, and export separate model summaries."""
import argparse
import json
import re
from datetime import UTC, datetime
from backend.scorecard.benchmarking.pilot import PRIVATE, ROOT, read_commit, mutate
from backend.scorecard.reviewers.contracts import ReviewResult
from backend.scorecard.reviewers.context import build_input
from .engine import changed_lines, evaluate
from .summary import aggregate

def load_case(benchmark_id):
    found=[]
    for batch in ("pilot","batch2","batch3"):
        found.extend(c for c in json.loads((PRIVATE/"dataset"/(batch+".json")).read_text(encoding="utf-8"))
                     if c["id"]==benchmark_id)
    if len(found)!=1: raise ValueError("Unknown or duplicate scenario")
    return found[0]

def load_run(run_id):
    if not re.fullmatch(r"[0-9a-f]{32}",run_id):
        raise ValueError("Invalid run ID")
    path=PRIVATE/"reviewer_runs"/(run_id+".json")
    result=ReviewResult.model_validate_json(path.read_text(encoding="utf-8"))
    if result.run_id!=run_id:
        raise ValueError("Run receipt identity mismatch")
    return result

def manual_path(run_id):
    return PRIVATE/"adjudications"/(run_id+".json")

def adjudications(run_id):
    path=manual_path(run_id)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

def evaluate_run(run_id,baseline="ticket-baseline-v0.4"):
    result=load_run(run_id)
    current=build_input(result.benchmark_id,baseline,result.condition)
    if current.baseline_commit!=result.baseline_commit or current.input_sha256!=result.input_sha256:
        raise ValueError("Review receipt does not match verified baseline and exact input")
    case=load_case(result.benchmark_id)
    source=read_commit(result.baseline_commit,case["file"])
    proposed,_=mutate({case["file"]:source},case)
    spans=changed_lines(source,proposed[case["file"]])
    rubric=json.loads((PRIVATE/"dataset"/"matching_rubric.json").read_text(encoding="utf-8"))
    groups=rubric.get(case["id"],[])
    scored=evaluate(result,case,spans,groups,adjudications(run_id))
    out=PRIVATE/"evaluations"/(run_id+".json")
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(scored,indent=2),encoding="utf-8")
    return scored

def report(scored):
    print(f"{scored['benchmark_id']} | {scored['source']} | finalized={scored['finalized']}")
    print(f"TP={scored['tp']} FP={scored['fp']} FN={scored['fn']} | pending={scored['pending']} duplicates={scored['duplicates']}")
    for row in scored["decisions"]:
        print(f"Finding {row['finding_index']}: {row['decision']} ({row['method']}) — {row['reason']}")
    print("Metrics:",json.dumps(scored["metrics"]))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    subs=p.add_subparsers(dest="command",required=True)
    score=subs.add_parser("score");score.add_argument("--run",required=True)
    adj=subs.add_parser("adjudicate");adj.add_argument("--run",required=True)
    adj.add_argument("--finding",type=int,required=True)
    adj.add_argument("--decision",required=True,choices=("match","false_positive","partial","valid_unannotated","duplicate"))
    adj.add_argument("--reason",required=True)
    subs.add_parser("summary")
    args=p.parse_args()
    if args.command=="score":
        report(evaluate_run(args.run));return
    if args.command=="adjudicate":
        result=load_run(args.run)
        case=load_case(result.benchmark_id)
        if not 0<=args.finding<len(result.findings) or not args.reason.strip():
            p.error("Valid zero-based finding number and reason required")
        if args.decision=="match" and case["kind"]!="defect":
            p.error("Cannot match an injected defect in a clean control")
        records=adjudications(args.run)
        previous=records.get(str(args.finding))
        records[str(args.finding)]={"decision":args.decision,"reason":args.reason,
            "recorded_at":datetime.now(UTC).isoformat(),"previous":previous}
        dest=manual_path(args.run);dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(json.dumps(records,indent=2),encoding="utf-8")
        report(evaluate_run(args.run));return
    runs=[]
    for path in sorted((PRIVATE/"reviewer_runs").glob("*.json")):
        runs.append(evaluate_run(path.stem))
    summary=aggregate(runs)
    output=ROOT/"reports"/"review_summary.json"
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps({"groups":summary,"note":"Only finalized live and manual runs; incomplete coverage is not a leaderboard."},indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))
    print(f"Saved: {output.relative_to(ROOT)}")

if __name__=="__main__":
    main()
