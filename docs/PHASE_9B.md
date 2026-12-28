# Phase 9B — Matched cross-model leaderboard

Use finalized live receipts for three explicitly selected experiments. Each must
have all 40 distinct benchmark IDs at condition A, repeat 1, with the same baseline,
input hashes, categories and defect/control labels. Distinct models are required.
The Groq-hosted models GPT-OSS and Qwen are separate configurations, not distinct
API providers. OpenRouter is implemented but was rate-limited in live trials.
These models use custom review prompts rather than branded reviewer products.

```powershell
python -m backend.scorecard.evaluation.leaderboard --experiments gemini-full-A gptoss-full-A qwen-full-A
```

This reads private local receipts and adjudications, re-evaluates the recorded
findings, and saves aggregate JSON and CSV without private diffs, case-level
answers, API keys, prompts or provider response IDs. It performs no API calls.

The report ranks strict micro F1 and includes category recall, precision,
recall, clean-control false alarms, latency and token telemetry. Confidence
intervals use 3,000 deterministic stratified scenario bootstrap resamples;
each sample keeps 30 defective and 10 clean scenarios, with identical sampled
scenario IDs across models. Intervals are exploratory and do not quantify
run-to-run variation for condition A. Model differences are not necessarily
statistically significant. Different providers' token counts and latency
include different tokenizers, decoding and serving infrastructures, and should
not be interpreted as pure hardware-independent model speed.

Cost fields are observed amounts only; unknown costs remain null. Do not
assume a free-tier API reports actual charges or that a missing value is zero.

The dashboard's Leaderboard page reads only the sanitized aggregate report.
Existing context experiment and private inspection views remain local.
No leaderboard is created from mock data.

Run tests and build before committing. Verify the real leaderboard at
http://127.0.0.1:5174 after restarting the backend. Keep `.private` ignored.

Next: matched repeated context experiments for the two additional models where
free quotas permit, documented cost estimates, security/reproducibility review
and research report. The current leaderboard is a single-condition comparison.
