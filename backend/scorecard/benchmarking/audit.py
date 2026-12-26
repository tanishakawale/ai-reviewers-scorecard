"""Aggregate private verification receipts into a sanitized dataset summary."""
import argparse
from collections import Counter
import hashlib
import json
from .pilot import ROOT, PRIVATE, git

EXPECTED={"race_condition":5,"authorization":5,"business_logic":5,"sql_injection":5,
          "transaction_integrity":5,"edge_case":5,"clean":10}

def audit(baseline):
    commit=git("rev-parse","--verify",f"{baseline}^{{commit}}")
    manifest={}
    for batch in ("pilot","batch2","batch3"):
        for case in json.loads((PRIVATE/"dataset"/(batch+".json")).read_text(encoding="utf-8")):
            if case["id"] in manifest:
                raise ValueError("Duplicate manifest identifier")
            manifest[case["id"]]=case
    observed={}
    reports=sorted((PRIVATE/"verification").glob("*/verification.json"),key=lambda p:p.stat().st_mtime)
    for path in reports:
        for item in json.loads(path.read_text(encoding="utf-8")):
            case=manifest.get(item["id"])
            if not case or item["baseline_commit"]!=commit:
                continue
            if item["kind"]!=case["kind"] or item["category"]!=case["category"] or item["test"]!=case["test"]:
                continue
            patch=path.parent/(item["id"]+".diff")
            if not patch.is_file() or hashlib.sha256(patch.read_bytes()).hexdigest()!=item["patch_sha256"]:
                continue
            expected="assertion_failure" if case["kind"]=="defect" else "pass"
            valid=(item["verified"] and item["baseline_result"]=="pass" and item["variant_result"]==expected)
            if case["kind"]=="control":
                full=item.get("full_control_suite") or {}
                valid=valid and full.get("ran",0)>1 and not any(full.get(k,1) for k in ("failures","errors","skips"))
            observed[item["id"]]=bool(valid)
    verified=Counter(manifest[k]["category"] for k,v in observed.items() if v)
    complete=verified==Counter(EXPECTED) and len(manifest)==40
    for category,target in EXPECTED.items():
        print(f"{category}: {verified[category]}/{target}")
    print(f"Total verified: {sum(verified.values())}/40")
    if complete:
        output=ROOT/"reports"/"dataset_verification.json"
        output.write_text(json.dumps({"baseline_commit":commit,"verified_cases":40,
                           "category_counts":dict(verified),"reviewer_results_collected":False},indent=2)+"\n",encoding="utf-8")
        print("Sanitized verification summary written to reports/dataset_verification.json")
    else:
        print("Dataset incomplete. Resolve unverified cases before running reviewers.")
    return complete

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline",default="ticket-baseline-v0.4")
    args=parser.parse_args()
    raise SystemExit(0 if audit(args.baseline) else 1)
