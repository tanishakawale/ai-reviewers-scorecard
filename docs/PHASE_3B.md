# Phase 3B — Second benchmark batch

This adds 12 defect candidates (two per category) and four clean controls.
Together with the verified pilot, the dataset will contain 16 defects and
6 controls if all new candidates pass verification. Further cases are
required to reach 30/10.

Keep the original baseline tag. No ticket application file is modified.

```powershell
python -m backend.scorecard.benchmarking.pilot --baseline ticket-baseline-v0.4 --dataset batch2 --dry-run
python -m backend.scorecard.benchmarking.pilot --baseline ticket-baseline-v0.4 --dataset batch2 --local-only
```

Expect several minutes: cases execute sequentially and controls run the full
ticket suite, keeping laptop memory use low. Each race regression coordinates
two local requests around a database read. Timeouts and skipped tests are not
valid defect detections. Verify actual results and investigate any failures.

SQL scenarios use synthetic quote-bearing inputs only; the tests verify
input handling and the private source annotations document unsafe query construction.
They do not execute destructive SQL, target other databases, or demonstrate
unauthorized access to real systems. The private regression file and exact
mutations remain excluded from the public repository and reviewer inputs.
