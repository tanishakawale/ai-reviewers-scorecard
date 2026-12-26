# Phase 6A — Budgeted benchmark orchestration

A local SQLite ledger records immutable experiment plans, globally deduplicated
job identities, request attempts, results, failure states and budget consumption.
This adds no Docker services. The long-term backend reporting store can later
use PostgreSQL; the durable orchestration ledger is deliberately lightweight.

A job is uniquely defined by provider, requested model, baseline commit, scenario,
input hash, context condition and repetition number. Existing matching real
receipts are reused without spending a new request. All requests are sequential.
One API attempt is charged against the hard request budget before making the
call, even if it fails. This is a request-count cap, not a verified currency cap.

## Small pilot

```powershell
python -m pytest -q
python -m backend.scorecard.orchestration.cli plan --name gemini-pilot --model gemini-flash-lite-latest --cases SC-001,SC-002,SC-005,SC-007,SC-010,SC-017 --conditions A --repeats 1 --max-calls 5
python -m backend.scorecard.orchestration.cli run --name gemini-pilot --confirm-live
python -m backend.scorecard.evaluation.cli summary
```

Enter the API key once at the hidden prompt. The earlier SC-001 review should be
reused, leaving at most five new API attempts in this experiment.

To inspect or resume:
```powershell
python -m backend.scorecard.orchestration.cli status --name gemini-pilot
python -m backend.scorecard.orchestration.cli run --name gemini-pilot --confirm-live
```

A rate limit pauses the experiment until its cooldown expires. Other ambiguous
failures are not retried automatically, because a timed-out provider call might
have been processed or billed. If the process is forcibly stopped, explicitly
recover it only after ensuring it is no longer running. Completed receipts are
retained. An uncertain retry requires acknowledgment of possible duplicate
charges; extending the request budget is a separate explicit action.

The current adapter records actual model-version metadata and pauses if it
changes mid-experiment. Never pool versions or fixture results. The pilot is
not a completed comparative research experiment; 3x3 repeated conditions and
additional independent reviewers are still required.

All ledgers and raw results remain in .private. Only sanitized aggregate
metrics are written to reports.
