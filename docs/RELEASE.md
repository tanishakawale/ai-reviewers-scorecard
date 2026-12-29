# v1.0 release checklist

Run from the existing authorized local repository. Preserve `.private`, the
database volume, benchmark tag and original result files.

1. Start the existing local PostgreSQL container and run tests.
2. Generate the research report from the saved local evidence:

```powershell
python -m backend.scorecard.evaluation.release_report --usd-inr 90
```

The generator must verify 312 distinct live receipts and exact 24-receipt
overlap between the studies. It validates aggregate file hashes, baseline
and ledger identities and checks previously finalized scores against the
published aggregate metrics. It does not independently redo regression
tests or adjudications. The FX parameter is an example planning assumption.
It performs no network requests.

3. Run the frontend build and review generated documentation.
4. Stage just the intended source, tests and docs, then run:
```powershell
python -m backend.scorecard.security_audit
git diff --cached --stat
```
5. Commit and push; confirm CI. Tag v1.0.0 only after verification.
6. Review Git history and the staged evidence before making the repository
public. No deliberate defect patches, confidential answers, raw receipts
or credentials should be published. The full private dataset is not
included; do not claim unrestricted reproducibility.

The historical manifest is not regenerated for documentation-only changes.
It verifies the previous report snapshot and frontend lockfile, not the
current HEAD. Review the generated cost estimates as hypothetical paid-tier
prices on the documented date, not observed billing.
