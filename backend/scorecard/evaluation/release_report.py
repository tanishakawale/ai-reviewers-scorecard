"""Build a release report from existing verified aggregates and local live receipts. No API calls."""
import argparse
from hashlib import sha256
import json
import math
import sqlite3

from backend.scorecard.benchmarking.pilot import ROOT, PRIVATE
from backend.scorecard.security_audit import REQUIRED_REPORTS, git, private_fields
from .cli import load_run
from .summary import aggregate
from .experiments import consistency

MODELS = {
    "gemini": ("gemini-flash-lite-latest", "gemini-3.5-flash-lite", .30, 2.50,
               "https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite"),
    "gptoss": ("openai/gpt-oss-120b", "openai/gpt-oss-120b", .33, .71,
               "https://console.groq.com/docs/model/openai/gpt-oss-120b"),
    "qwen": ("qwen/qwen3.8-27b", "qwen/qwen3.8-27b", .80, 4.00,
             "https://console.groq.com/docs/model/qwen/qwen3.8-27b"),
}
PRICE_DATE = "2026-12-30"

def require(ok, message):
    if not ok:
        raise ValueError(message)

def read_aggregates(root):
    folder = root / "reports"
    manifest = json.loads((folder / "reproducibility.json").read_text(encoding="utf-8"))
    baseline = git("rev-parse", "--verify", "ticket-baseline-v0.4^{commit}", root=root).decode().strip()
    require(manifest["baseline_commit"] == baseline, "Manifest baseline mismatch")
    reports = {}
    for name in REQUIRED_REPORTS:
        raw = (folder / name).read_bytes()
        require(sha256(raw).hexdigest() == manifest["aggregate_report_sha256"][name],
                "Aggregate digest changed: " + name)
        data = json.loads(raw)
        require(data["baseline_commit"] == baseline and not private_fields(data),
                "Aggregate baseline or sanitization mismatch: " + name)
        reports[name] = data
    require(sha256((root / "frontend/package-lock.json").read_bytes()).hexdigest()
            == manifest["frontend_lock_sha256"], "Frontend lockfile digest changed")
    dataset = reports["dataset_verification.json"]
    from backend.scorecard.benchmarking.audit import EXPECTED
    require(dataset["verified_cases"] == 40 and dataset["category_counts"] == EXPECTED,
            "Incomplete dataset verification")
    return baseline, reports

def records(db, name, baseline):
    jobs = db.execute(
        "SELECT j.spec,j.result_id,j.state FROM experiment_jobs e JOIN jobs j ON "
        "j.job_key=e.job_key WHERE e.name=? ORDER BY e.ordinal", (name,)).fetchall()
    output = []
    for spec_raw, run_id, state in jobs:
        require(state == "succeeded" and run_id, "Unsuccessful job: " + name)
        spec = json.loads(spec_raw)
        rec = load_run(run_id)
        require(rec.source == "live_api" and rec.baseline_commit == baseline
                and all(getattr(rec, k) == spec[k] for k in
                        ("benchmark_id", "condition", "baseline_commit", "input_sha256", "model")),
                "Invalid live receipt identity: " + name)
        score = json.loads((PRIVATE / "evaluations" / (run_id + ".json")).read_text(encoding="utf-8"))
        require(score["finalized"] and all(score[k] == getattr(rec, k) for k in
                ("run_id", "benchmark_id", "condition", "model", "model_version", "baseline_commit",
                 "source", "reviewer", "total_tokens", "cost_usd", "latency_ms")),
                "Unfinalized or inconsistent evaluation: " + name)
        output.append((spec, rec, score))
    return output

def validate_overlap(full, context):
    full_slots = {(s["benchmark_id"],s["condition"],s["repetition"]):r.run_id for s,r,_ in full}
    ctx_slots = {(s["benchmark_id"],s["condition"],s["repetition"]):r.run_id for s,r,_ in context}
    full_ids, ctx_ids = set(full_slots.values()), set(ctx_slots.values())
    require(len(full) == len(full_slots) == len(full_ids) == 40
            and len(context) == len(ctx_slots) == len(ctx_ids) == 72,
            "Duplicate or missing experiment slots")
    common = full_slots.keys() & ctx_slots.keys()
    require(len(common) == 8 and all(k[1:] == ("A",1) and full_slots[k] == ctx_slots[k] for k in common)
            and len(full_ids & ctx_ids) == 8, "Unexpected experiment overlap")
    return full_ids | ctx_ids

def cost_tokens(rec, key):
    """Groq completion tokens already include reasoning; Gemini reports thoughts separately."""
    if rec.input_tokens is None or rec.output_tokens is None:
        return None
    if (rec.model, rec.model_version) != MODELS[key][:2]:
        return None
    output = rec.output_tokens + ((rec.thinking_tokens or 0) if key == "gemini" else 0)
    if rec.total_tokens is None or rec.input_tokens + output != rec.total_tokens:
        return None
    return rec.input_tokens, output

def estimate(rows, key, fx):
    totals = [cost_tokens(r,key) for _,r,_ in rows]
    valid = [v for v in totals if v is not None]
    if len(valid) != len(rows) or not valid:
        return None, len(valid)
    input_rate, output_rate = MODELS[key][2:4]
    dollars = sum(i*input_rate + o*output_rate for i,o in valid) / 1_000_000 / len(valid)
    return {"usd_per_review":dollars,"inr_per_1000_reviews":dollars * fx * 1000,
            "input_tokens":sum(i for i,_ in valid),"billable_output_tokens_estimate":sum(o for _,o in valid)}, len(valid)

def validate_group(rows, expected, repeated=False):
    scores = [score for _,_,score in rows]
    result = aggregate(scores)
    require(len(result) == 1, "Mixed model identity in group")
    actual = result[0]
    require(all(expected.get(k) == v for k,v in actual.items()), "Receipt aggregates differ from published report")
    if repeated:
        require(expected["consistency"] == consistency(scores), "Consistency report mismatch")

def pct(v):
    return "N/A" if v is None else f"{100*v:.1f}%"
def num(v, digits=2):
    return "N/A" if v is None else f"{v:.{digits}f}"
def table(headers, rows):
    return "\n".join(["| "+" | ".join(headers)+" |","| "+" | ".join(["---"]*len(headers))+" |"]+
                     ["| "+" | ".join(map(str,row))+" |" for row in rows])

def render(baseline, rank, study, costs, fx, unique):
    rows = rank["models"]
    best = rows[0]
    most_fp = max(rows,key=lambda r:r["micro"]["fp"])["micro"]["fp"]
    fp_models = ", ".join(r["model"] for r in rows if r["micro"]["fp"]==most_fp)
    cats = sorted(rows[0]["categories"])
    detection = {cat:sum(r["categories"][cat]["tp"] for r in rows) for cat in cats}
    lowest = min(detection.values())
    hardest = ", ".join(cat for cat in cats if detection[cat]==lowest)
    fastest = min((r for r in rows if r["average_latency_ms"] is not None),key=lambda r:r["average_latency_ms"],default=None)
    lines = [
        "# AI Reviewer's Scorecard — Research report",
        "",
        "## Abstract",
        "",
        f"We evaluated three custom-prompted AI code-review configurations over a regression-verified synthetic ticket-booking benchmark of 30 defects and 10 clean changes. "
        f"The full diff-only comparison contains 120 live reviews; a matched eight-scenario context study contains 216 review slots. "
        f"After verifying shared receipts, the total is **{unique} unique successful live reviews**. "
        f"The leading configuration was {best['model']}, with {pct(best['micro']['f1'])} strict micro F1. Results describe this benchmark, not software review performance in general.",
        "",
        "## 1. Methodology",
        "",
        f"Frozen baseline: `{baseline}` (`ticket-baseline-v0.4`). Six categories of five defects each, plus ten clean controls. Each variant starts independently from the baseline. A defect must fail its regression assertion while the baseline passes; clean controls must pass their regression and full ticket test suite.",
        "",
        "A: neutral diff only. B: identical diff plus allowlisted application source. C: B plus architecture and general business invariants. Ground truth annotations, regression tests and verification receipts are excluded from prompts. The full experiment is one repeat per model; the context study is six defective and two clean scenarios, three contexts and three repeats per model. The same input hashes and case labels are checked in the comparative-report pipeline.",
        "",
        "A finding matches when its file, changed-line neighborhood and defect mechanism/impact satisfy the rubric, or a recorded adjudication confirms the match. Ambiguity requires review by the operator. One injected bug earns at most one TP; duplicates do not increase TP or FP. Partial findings count as FP under the strict rubric and do not prevent FN unless another finding matches. Valid unannotated findings are retained separately; undefined precision or recall remains undefined. Adjudication was AI-assisted, not independently blinded.",
        "",
        "Micro precision = TP/(TP+FP); recall = TP/(TP+FN); F1 = 2TP/(2TP+FP+FN). Category macro metrics average defined scores over defect categories. Clean false-alarm rate is the proportion of clean runs with at least one strict FP.",
        "",
        "## 2. Full diff-only benchmark",
        "",
        table(["Model","Version","TP","FP","FN","Precision","Recall","Micro F1","95% F1 interval","Clean false alarms"],
              [[r["model"], r["model_version"], r["micro"]["tp"],r["micro"]["fp"],r["micro"]["fn"],
                pct(r["micro"]["precision"]),pct(r["micro"]["recall"]),pct(r["micro"]["f1"]),
                "–".join(pct(v) for v in r["f1_ci95"]),pct(r["clean_false_alarm_rate"])] for r in rows]),
        "",
        table(["Model","Macro precision","Macro recall","Macro F1"],
              [[r["model"]]+[pct(r["macro_by_defect_category"][k]) for k in ("precision","recall","f1")] for r in rows]),
        "",
        f"**Most detected:** {best['model']} leads by micro F1. Most strict false positives: {fp_models} ({most_fp} each). The lowest pooled category detection is {hardest} ({lowest}/15 model-scenario observations).",
        "",
        "### Detection by bug category",
        "",
        table(["Category"]+[r["model"] for r in rows],
              [[cat]+[f"{r['categories'][cat]['tp']}/5 ({pct(r['categories'][cat]['detection_rate'])})" for r in rows] for cat in sorted(rows[0]["categories"])]),
        "",
        "### Paired F1 differences",
        "",
        table(["Second minus first","Difference (percentage points)","95% interval (pp)"],
              [[p["second"]+" − "+p["first"],num(p["difference"]*100)," to ".join(num(v*100) for v in p["ci95"])] for p in rank["paired_f1_differences"]]),
        "",
        f"Intervals use {rank['draws']:,} paired stratified scenario bootstrap draws (seed {rank['seed']}); they describe scenario sampling, not repeated inference uncertainty. Small synthetic dataset and shared application limit generalization.",
        "",
        "## 3. Context and consistency",
        "",
        table(["Model","Context","TP","FP","FN","Precision","Recall","F1","Detection agreement","Clean false alarms"],
              [[m["model"],c,r["micro"]["tp"],r["micro"]["fp"],r["micro"]["fn"],pct(r["micro"]["precision"]),
                pct(r["micro"]["recall"]),pct(r["micro"]["f1"]),pct(r["consistency"]["mean_pairwise_detection_agreement"]),
                pct(r["clean_false_alarm_rate"])] for m in study["models"] for c,r in sorted(m["conditions"].items())]),
        "",
        "Best F1 by model on this subset: "+"; ".join(m["model"]+": "+", ".join(c for c,r in m["conditions"].items() if r["micro"]["f1"]==max(v["micro"]["f1"] for v in m["conditions"].values())) for m in study["models"])+".",
        "",
        "Context effects vary by model. A perfect score on the eight-scenario subset is not a perfect full-benchmark score. Each condition has only six underlying defective scenario clusters and two clean clusters. Agreement measures whether a defect was detected across repetitions, not whether wording, severity or all findings were identical. Paired context recall intervals and bootstrap settings are available in [context-study.json](../reports/context-study.json).",
        "",
        "## 4. Latency, tokens and cost",
        "",
        table(["Model","Mean (ms)","Median (ms)","P95 (ms)","Observed total tokens","Observed cost coverage"],
              [[r["model"],num(r["average_latency_ms"]),num(r["median_latency_ms"]),num(r["p95_latency_ms"]),
                r["total_observed_tokens"],f"{r['cost_known_runs']}/{r['finalized_runs']}"] for r in rows]),
        "",
        (f"Fastest observed mean: {fastest['model']} ({num(fastest['average_latency_ms'])} ms)." if fastest else "Mean latency unavailable."),
        "",
        "Successful API response latency excludes pacing, rejected calls and retry delays. Tokens and latencies are provider-specific telemetry rather than hardware-independent measures.",
        "",
        f"### Hypothetical paid-tier estimate ({PRICE_DATE})",
        "",
        f"Standard uncached input/output prices, in USD per million tokens; INR conversion uses an **illustrative planning assumption of ₹{fx:g}/USD**, not a verified exchange rate. Charges were not observed for the Gemini/Groq runs, and these estimates are not invoices. No free-quota discounts, caching, failed attempts, subscriptions, taxes, or infrastructure costs are included. Local hardware and electricity costs were not metered.",
        "",
        table(["Model","Input USD/M","Output USD/M","Source"],
              [[m[1],m[2],m[3],f"[Official pricing]({m[4]})"] for m in MODELS.values()]),
        "",
        "Estimated mean USD/review = sum(input tokens × input price + billable output tokens × output price) / (1,000,000 × reviews). Gemini thought tokens are added to candidate tokens; Groq reasoning is included in completion tokens. Estimates require complete, reconcilable token telemetry for the exact model. Missing telemetry produces N/A, not zero.",
        "",
        table(["Model","Study","Verified token coverage","Est. USD/review","Est. INR/1,000 reviews"],
              [[c["model"],c["study"],f"{c['valid']}/{c['runs']}",
                num(c["estimate"]["usd_per_review"],6) if c["estimate"] else "N/A",
                num(c["estimate"]["inr_per_1000_reviews"]) if c["estimate"] else "N/A"] for c in costs]),
        "",
        "## 5. Reproducibility and limitations",
        "",
        "- The local release generator checks the aggregate digests, ledger identities, finalized scores, shared receipts and recomputed aggregate metrics without calling reviewers.",
        "- Git tag, tests, locked frontend dependencies and installed-version manifest support repeatable engineering verification. Python version ranges are not a complete lockfile.",
        "- Private benchmark patches, exact answers and raw receipts remain withheld to protect evaluation integrity. Public readers can reproduce the clean tests and inspect aggregate evidence, but cannot independently reproduce all 40 private scenarios or adjudications without authorized dataset access.",
        "- The comparison uses Gemini and two models served through Groq, not three separate vendors or commercial PR reviewer products. OpenRouter was rate-limited and excluded from results.",
        "- Live model aliases and serving configurations may change; prompts, sample selection and adjudication can influence results. There is no independent second adjudicator or inter-rater validation.",
        "- The harness is process/database-isolated, not an arbitrary-code sandbox. The dashboard is loopback-only, not a hardened public deployment.",
        "",
        "## 6. Future work",
        "",
        "1. Extend the dataset to independent applications and languages with a held-out test set.",
        "2. Double-blind independent adjudication and inter-rater reliability with disagreement resolution.",
        "3. Authorized commercial PR-review integrations, with explicit comparison limits for unavailable context control.",
        "4. Larger randomized context studies, pinned model snapshots where available, stronger isolation and exact billing reconciliation.",
        "",
        "## 7. Evidence",
        "",
        "- [Dataset verification](../reports/dataset_verification.json)",
        "- [Full leaderboard JSON](../reports/leaderboard.json) · [CSV](../reports/leaderboard.csv)",
        "- [Matched context study JSON](../reports/context-study.json) · [CSV](../reports/context-study.csv)",
        "- [Reproducibility manifest](../reports/reproducibility.json)",
        "- [Security and publication limits](SECURITY.md)",
        "",
    ]
    return "\n".join(lines)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--usd-inr",type=float,default=90.0,help="Illustrative INR/USD planning conversion, not live FX")
    args=parser.parse_args()
    require(math.isfinite(args.usd_inr) and args.usd_inr>0,"Positive finite INR conversion required")
    baseline, reports = read_aggregates(ROOT)
    rank, study = reports["leaderboard.json"], reports["context-study.json"]
    require(rank["reviews"]==120 and study["reviews"]==216 and len(rank["models"])==len(study["models"])==3,
            "Unexpected release study sizes")
    db_path=PRIVATE/"orchestration/runs.sqlite3"
    all_ids=set(); costs=[]
    with sqlite3.connect(db_path.resolve().as_uri()+"?mode=ro",uri=True) as db:
        for key,model in MODELS.items():
            full_name, ctx_name = key+"-full-A", key+"-context-repeat3"
            full, ctx = records(db,full_name,baseline), records(db,ctx_name,baseline)
            ids=validate_overlap(full,ctx)
            require(not all_ids.intersection(ids),"Cross-model receipt overlap")
            all_ids.update(ids)
            public_full = next(r for r in rank["models"] if r["experiment"]==full_name)
            public_context = next(r for r in study["models"] if r["experiment"]==ctx_name)
            require(public_full["model"]==public_context["model"]==model[0],"Unexpected model identity")
            validate_group(full,public_full)
            groups=[("Full A",full)]
            for c in "ABC":
                subset=[r for r in ctx if r[0]["condition"]==c]
                require(len(subset)==24,"Incomplete context group")
                validate_group(subset,public_context["conditions"][c],True)
                groups.append(("Context "+c,subset))
            for label,group in groups:
                est,valid=estimate(group,key,args.usd_inr)
                costs.append({"model":model[0],"study":label,"runs":len(group),"valid":valid,"estimate":est})
    require(len(all_ids)==312,"Expected 312 unique live receipts")
    report=render(baseline,rank,study,costs,args.usd_inr,len(all_ids))
    (ROOT/"docs/RESEARCH_REPORT.md").write_text(report,encoding="utf-8")
    print("Verified 120 full reviews + 216 context slots − 24 shared receipts = 312 unique live reviews.")
    print("Saved docs/RESEARCH_REPORT.md (observed results and labeled paid-tier estimates).")
if __name__=="__main__":
    main()
