# Phase 7 — Context effects and repeated-review consistency

Use the named orchestration ledger to report exactly the cases and repetitions
that belong to an experiment. The full 40-case condition-A result must not be
compared directly to the smaller context experiment.

```powershell
python -m backend.scorecard.evaluation.experiments --name gemini-full-A
python -m backend.scorecard.evaluation.experiments --name gemini-context-repeat3
```

Each command exports aggregate JSON and CSV under reports. A/B/C comparisons
use the same scenario/repetition slots, excluding incomplete or pending slots
from every condition. The report lists coverage and exclusions, micro scores,
per-category detection, clean-control false alarms, latency and token usage.

Consistency is binary strict defect-detection agreement among repeated reviews
of each defective case. The reported rate averages pairwise agreement per case;
always-missed cases can have high consistency, so also report the always-detected
rate. It is not semantic similarity of review wording.

Exploratory 95% percentile intervals use 5,000 scenario-cluster bootstrap draws
with a fixed seed. Paired condition differences resample the same cases across
conditions, preserving repeated observations. The context study has only six
defective scenario clusters, and the synthetic dataset is not representative
of all real-world software. Do not interpret these intervals as guarantees of
general productivity or accuracy. Human review of deterministic and assisted
adjudications is needed before publication. Provider failures and retries are
tracked separately from review outcomes.

Actual review output and per-case ground truth remain private. Currency cost is
not inferred from tokens when billing information is unavailable.
