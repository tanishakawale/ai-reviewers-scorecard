# Phase 11 — Comparative context study

The matched report combines the final three-repeat experiments. Each model
must supply the same 72 distinct slots: eight scenarios, three context
conditions, three repetitions. All receipts must be finalized and from live APIs.
Input hashes, case labels, baseline commit and repeat identity are checked
before any comparison. Duplicate receipts are rejected.

```powershell
python -m backend.scorecard.evaluation.context_study --experiments gemini-context-repeat3 gptoss-context-repeat3 qwen-context-repeat3
python -m pytest -q
cd frontend
npm run build
cd ..
```

Open the Context experiments dashboard after restarting the backend. It shows
F1, precision, recall, pairwise detection agreement, raw counts, mean/median/P95
latency, tokens and paired recall differences. CSV and JSON are aggregate only.
The executable uses existing private receipts, not new model requests.

The experiment covers 216 review slots (72 per model), not 216 new calls in
addition to the 120-review full benchmark: 24 reviews are shared with that
benchmark, so the combined unique count is 312. Each condition contains
18 defective observations and six clean controls, from only six defect clusters
and two control clusters. The paired bootstrap resamples scenarios, preserving
repeated observations. Confidence intervals describe exploratory scenario
variation, not real-world generalization or independent replication.
Consistency refers to detection agreement, not identical review text.

This report does not replace the separate full 40-scenario leaderboard.
Context results must not be pooled into the condition-A full benchmark.
Provider-returned model identities are not a guarantee of frozen weights.
AI-assisted adjudication and unequal context lengths are study limitations.
Unknown cost stays null.

Only sanitized aggregate reports are intended for publication; never publish
private manifests, ground-truth annotations, raw model receipts or API keys.
