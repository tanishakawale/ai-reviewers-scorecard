# Phase 3C — Complete dataset candidates

Batch 3 contains the final 14 defect candidates and 4 clean controls. All
40 candidate changes are independent from the tagged golden baseline.

```powershell
python -m backend.scorecard.benchmarking.pilot --baseline ticket-baseline-v0.4 --dataset batch3 --dry-run
python -m backend.scorecard.benchmarking.pilot --baseline ticket-baseline-v0.4 --dataset batch3 --local-only
python -m backend.scorecard.benchmarking.audit --baseline ticket-baseline-v0.4
```

The audit checks private receipts, baseline identity, category and test IDs,
variant patch hashes, and pass/fail outcomes. It only creates a sanitized
public summary when all 40 scenarios are verified. It is a dataset validation
summary, not an AI reviewer evaluation. Keep the original tagged baseline.

This batch uses synthetic fault injection to confirm transactional rollback,
coordinated local concurrent requests to check synchronization, and benign
quote-bearing inputs to exercise unsafe SQL construction. No destructive SQL
or real data is used. Ground truth and private regression files must not be
committed, deployed, or shared with AI reviewers.
