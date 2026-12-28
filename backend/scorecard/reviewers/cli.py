"""One-call review CLI. No secrets in command-line arguments or stored results."""
import argparse
from pathlib import Path
from uuid import uuid4
from backend.scorecard.benchmarking.pilot import PRIVATE
from .contracts import ReviewPayload, ReviewResult
from .context import build_input
from .gemini import ReviewError
from .registry import OPTIONS, adapter, models, get_key

def save(result):
    root=PRIVATE/"reviewer_runs"
    root.mkdir(parents=True,exist_ok=True)
    path=root/(result.run_id+".json")
    with path.open("x",encoding="utf-8") as f:
        f.write(result.model_dump_json(indent=2))
    print(f"Saved: {path}")
    print(f"Source: {result.source}; reviewer: {result.reviewer}; model: {result.model}")
    print(f"Scenario: {result.benchmark_id}; findings: {len(result.findings)}")
    print(f"Latency (ms): {result.latency_ms}; total tokens: {result.total_tokens}; cost: {result.cost_usd}")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest="command",required=True)
    models_parser=subs.add_parser("models")
    models_parser.add_argument("--provider",choices=OPTIONS,default="gemini")
    for name in ("review","fixture","export","manual-import"):
        sub=subs.add_parser(name)
        sub.add_argument("--case",required=True)
        sub.add_argument("--baseline",default="ticket-baseline-v0.4")
        sub.add_argument("--condition",choices=("A","B","C"),default="A")
        if name=="review":
            sub.add_argument("--provider",choices=OPTIONS,default="gemini")
            sub.add_argument("--model",required=True)
            sub.add_argument("--confirm-live",action="store_true")
        if name=="manual-import":
            sub.add_argument("--reviewer",required=True)
            sub.add_argument("--model",required=True)
            sub.add_argument("--file",type=Path,required=True)
    args=parser.parse_args()
    try:
        if args.command=="models":
            for name in models(args.provider,get_key(args.provider)): print(name)
            return
        review_input=build_input(args.case,args.baseline,args.condition)
        if args.command=="export":
            path=PRIVATE/"review_inputs"/f"{args.case}-{args.condition}-{review_input.input_sha256[:12]}.txt"
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(review_input.prompt,encoding="utf-8",newline="\n")
            print(f"Review input saved: {path}")
            return
        if args.command=="review":
            if not args.confirm_live:
                parser.error("One real API call requires --confirm-live")
            save(adapter(args.provider,get_key(args.provider),args.model).review(review_input))
            return
        payload=(ReviewPayload.model_validate_json(args.file.read_text(encoding="utf-8"))
                 if args.command=="manual-import" else ReviewPayload(findings=[]))
        result=ReviewResult(run_id=uuid4().hex,benchmark_id=review_input.benchmark_id,
            baseline_commit=review_input.baseline_commit,condition=review_input.condition,
            input_sha256=review_input.input_sha256,reviewer=args.reviewer if args.command=="manual-import" else "Fixture (not real AI)",
            model=args.model if args.command=="manual-import" else "empty-fixture-v1",
            source="manual_import" if args.command=="manual-import" else "simulated_fixture",findings=payload.findings)
        save(result)
    except (ReviewError,ValueError,OSError) as exc:
        parser.exit(1,f"Review failed: {type(exc).__name__}: {str(exc) if isinstance(exc,ReviewError) else 'Check input, audit, model or file configuration.'}\n")

if __name__=="__main__":
    main()
