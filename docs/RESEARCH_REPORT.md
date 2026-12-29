# AI Reviewer's Scorecard — Research report

## Abstract

We evaluated three custom-prompted AI code-review configurations over a regression-verified synthetic ticket-booking benchmark of 30 defects and 10 clean changes. The full diff-only comparison contains 120 live reviews; a matched eight-scenario context study contains 216 review slots. After verifying shared receipts, the total is **312 unique successful live reviews**. The leading configuration was openai/gpt-oss-120b, with 95.1% strict micro F1. Results describe this benchmark, not software review performance in general.

## 1. Methodology

Frozen baseline: `a8607165f92a0fd42f2ca7681d7dfd97b3096870` (`ticket-baseline-v0.4`). Six categories of five defects each, plus ten clean controls. Each variant starts independently from the baseline. A defect must fail its regression assertion while the baseline passes; clean controls must pass their regression and full ticket test suite.

A: neutral diff only. B: identical diff plus allowlisted application source. C: B plus architecture and general business invariants. Ground truth annotations, regression tests and verification receipts are excluded from prompts. The full experiment is one repeat per model; the context study is six defective and two clean scenarios, three contexts and three repeats per model. The same input hashes and case labels are checked in the comparative-report pipeline.

A finding matches when its file, changed-line neighborhood and defect mechanism/impact satisfy the rubric, or a recorded adjudication confirms the match. Ambiguity requires review by the operator. One injected bug earns at most one TP; duplicates do not increase TP or FP. Partial findings count as FP under the strict rubric and do not prevent FN unless another finding matches. Valid unannotated findings are retained separately; undefined precision or recall remains undefined. Adjudication was AI-assisted, not independently blinded.

Micro precision = TP/(TP+FP); recall = TP/(TP+FN); F1 = 2TP/(2TP+FP+FN). Category macro metrics average defined scores over defect categories. Clean false-alarm rate is the proportion of clean runs with at least one strict FP.

## 2. Full diff-only benchmark

| Model | Version | TP | FP | FN | Precision | Recall | Micro F1 | 95% F1 interval | Clean false alarms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| openai/gpt-oss-120b | openai/gpt-oss-120b | 29 | 2 | 1 | 93.5% | 96.7% | 95.1% | 87.1%–100.0% | 10.0% |
| gemini-flash-lite-latest | gemini-3.5-flash-lite | 22 | 2 | 8 | 91.7% | 73.3% | 81.5% | 66.7%–92.9% | 0.0% |
| qwen/qwen3.8-27b | qwen/qwen3.8-27b | 15 | 1 | 15 | 93.8% | 50.0% | 65.2% | 47.6%–78.4% | 0.0% |

| Model | Macro precision | Macro recall | Macro F1 |
| --- | --- | --- | --- |
| openai/gpt-oss-120b | 96.7% | 96.7% | 96.7% |
| gemini-flash-lite-latest | 92.5% | 73.3% | 79.8% |
| qwen/qwen3.8-27b | 96.0% | 50.0% | 58.6% |

**Most detected:** openai/gpt-oss-120b leads by micro F1. Most strict false positives: openai/gpt-oss-120b, gemini-flash-lite-latest (2 each). The lowest pooled category detection is edge_case, transaction_integrity (8/15 model-scenario observations).

### Detection by bug category

| Category | openai/gpt-oss-120b | gemini-flash-lite-latest | qwen/qwen3.8-27b |
| --- | --- | --- | --- |
| authorization | 5/5 (100.0%) | 5/5 (100.0%) | 4/5 (80.0%) |
| business_logic | 5/5 (100.0%) | 3/5 (60.0%) | 2/5 (40.0%) |
| edge_case | 4/5 (80.0%) | 2/5 (40.0%) | 2/5 (40.0%) |
| race_condition | 5/5 (100.0%) | 4/5 (80.0%) | 2/5 (40.0%) |
| sql_injection | 5/5 (100.0%) | 5/5 (100.0%) | 5/5 (100.0%) |
| transaction_integrity | 5/5 (100.0%) | 3/5 (60.0%) | 0/5 (0.0%) |

### Paired F1 differences

| Second minus first | Difference (percentage points) | 95% interval (pp) |
| --- | --- | --- |
| gptoss-full-A − gemini-full-A | 13.60 | 1.62 to 28.42 |
| qwen-full-A − gemini-full-A | -16.26 | -32.06 to -1.73 |
| qwen-full-A − gptoss-full-A | -29.86 | -47.86 to -15.78 |

Intervals use 3,000 paired stratified scenario bootstrap draws (seed 20261228); they describe scenario sampling, not repeated inference uncertainty. Small synthetic dataset and shared application limit generalization.

## 3. Context and consistency

| Model | Context | TP | FP | FN | Precision | Recall | F1 | Detection agreement | Clean false alarms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gemini-flash-lite-latest | A | 13 | 3 | 5 | 81.2% | 72.2% | 76.5% | 88.9% | 0.0% |
| gemini-flash-lite-latest | B | 15 | 1 | 3 | 93.8% | 83.3% | 88.2% | 66.7% | 0.0% |
| gemini-flash-lite-latest | C | 12 | 1 | 6 | 92.3% | 66.7% | 77.4% | 77.8% | 0.0% |
| openai/gpt-oss-120b | A | 18 | 0 | 0 | 100.0% | 100.0% | 100.0% | 100.0% | 0.0% |
| openai/gpt-oss-120b | B | 18 | 0 | 0 | 100.0% | 100.0% | 100.0% | 100.0% | 0.0% |
| openai/gpt-oss-120b | C | 18 | 0 | 0 | 100.0% | 100.0% | 100.0% | 100.0% | 0.0% |
| qwen/qwen3.8-27b | A | 11 | 0 | 7 | 100.0% | 61.1% | 75.9% | 77.8% | 0.0% |
| qwen/qwen3.8-27b | B | 13 | 0 | 5 | 100.0% | 72.2% | 83.9% | 55.6% | 0.0% |
| qwen/qwen3.8-27b | C | 15 | 0 | 3 | 100.0% | 83.3% | 90.9% | 66.7% | 0.0% |

Best F1 by model on this subset: gemini-flash-lite-latest: B; openai/gpt-oss-120b: A, B, C; qwen/qwen3.8-27b: C.

Context effects vary by model. A perfect score on the eight-scenario subset is not a perfect full-benchmark score. Each condition has only six underlying defective scenario clusters and two clean clusters. Agreement measures whether a defect was detected across repetitions, not whether wording, severity or all findings were identical. Paired context recall intervals and bootstrap settings are available in [context-study.json](../reports/context-study.json).

## 4. Latency, tokens and cost

| Model | Mean (ms) | Median (ms) | P95 (ms) | Observed total tokens | Observed cost coverage |
| --- | --- | --- | --- | --- | --- |
| openai/gpt-oss-120b | 1622.22 | 1495.63 | 2893.32 | 37463 | 0/40 |
| gemini-flash-lite-latest | 2181.23 | 1486.58 | 4485.65 | 15481 | 0/40 |
| qwen/qwen3.8-27b | 646.06 | 547.81 | 1405.03 | 14220 | 0/40 |

Fastest observed mean: qwen/qwen3.8-27b (646.06 ms).

Successful API response latency excludes pacing, rejected calls and retry delays. Tokens and latencies are provider-specific telemetry rather than hardware-independent measures.

### Hypothetical paid-tier estimate (2026-12-30)

Standard uncached input/output prices, in USD per million tokens; INR conversion uses an **illustrative planning assumption of ₹90/USD**, not a verified exchange rate. Charges were not observed for the Gemini/Groq runs, and these estimates are not invoices. No free-quota discounts, caching, failed attempts, subscriptions, taxes, or infrastructure costs are included. Local hardware and electricity costs were not metered.

| Model | Input USD/M | Output USD/M | Source |
| --- | --- | --- | --- |
| gemini-3.5-flash-lite | 0.3 | 2.5 | [Official pricing](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite) |
| openai/gpt-oss-120b | 0.33 | 0.71 | [Official pricing](https://console.groq.com/docs/model/openai/gpt-oss-120b) |
| qwen/qwen3.8-27b | 0.8 | 4.0 | [Official pricing](https://console.groq.com/docs/model/qwen/qwen3.8-27b) |

Estimated mean USD/review = sum(input tokens × input price + billable output tokens × output price) / (1,000,000 × reviews). Gemini thought tokens are added to candidate tokens; Groq reasoning is included in completion tokens. Estimates require complete, reconcilable token telemetry for the exact model. Missing telemetry produces N/A, not zero.

| Model | Study | Verified token coverage | Est. USD/review | Est. INR/1,000 reviews |
| --- | --- | --- | --- | --- |
| gemini-flash-lite-latest | Full A | 40/40 | 0.000297 | 26.73 |
| gemini-flash-lite-latest | Context A | 24/24 | 0.000305 | 27.46 |
| gemini-flash-lite-latest | Context B | 24/24 | 0.001848 | 166.28 |
| gemini-flash-lite-latest | Context C | 24/24 | 0.001840 | 165.58 |
| openai/gpt-oss-120b | Full A | 40/40 | 0.000477 | 42.96 |
| openai/gpt-oss-120b | Context A | 24/24 | 0.000455 | 40.99 |
| openai/gpt-oss-120b | Context B | 24/24 | 0.002116 | 190.48 |
| openai/gpt-oss-120b | Context C | 24/24 | 0.002154 | 193.84 |
| qwen/qwen3.8-27b | Full A | 40/40 | 0.000487 | 43.79 |
| qwen/qwen3.8-27b | Context A | 24/24 | 0.000489 | 44.00 |
| qwen/qwen3.8-27b | Context B | 24/24 | 0.004207 | 378.61 |
| qwen/qwen3.8-27b | Context C | 24/24 | 0.004410 | 396.91 |

## 5. Reproducibility and limitations

- The local release generator checks the aggregate digests, ledger identities, finalized scores, shared receipts and recomputed aggregate metrics without calling reviewers.
- Git tag, tests, locked frontend dependencies and installed-version manifest support repeatable engineering verification. Python version ranges are not a complete lockfile.
- Private benchmark patches, exact answers and raw receipts remain withheld to protect evaluation integrity. Public readers can reproduce the clean tests and inspect aggregate evidence, but cannot independently reproduce all 40 private scenarios or adjudications without authorized dataset access.
- The comparison uses Gemini and two models served through Groq, not three separate vendors or commercial PR reviewer products. OpenRouter was rate-limited and excluded from results.
- Live model aliases and serving configurations may change; prompts, sample selection and adjudication can influence results. There is no independent second adjudicator or inter-rater validation.
- The harness is process/database-isolated, not an arbitrary-code sandbox. The dashboard is loopback-only, not a hardened public deployment.

## 6. Future work

1. Extend the dataset to independent applications and languages with a held-out test set.
2. Double-blind independent adjudication and inter-rater reliability with disagreement resolution.
3. Authorized commercial PR-review integrations, with explicit comparison limits for unavailable context control.
4. Larger randomized context studies, pinned model snapshots where available, stronger isolation and exact billing reconciliation.

## 7. Evidence

- [Dataset verification](../reports/dataset_verification.json)
- [Full leaderboard JSON](../reports/leaderboard.json) · [CSV](../reports/leaderboard.csv)
- [Matched context study JSON](../reports/context-study.json) · [CSV](../reports/context-study.csv)
- [Reproducibility manifest](../reports/reproducibility.json)
- [Security and publication limits](SECURITY.md)
