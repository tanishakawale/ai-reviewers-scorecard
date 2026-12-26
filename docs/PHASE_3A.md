# Phase 3A — Private benchmark pilot

The pilot contains four independent defective versions and two clean controls.
The private dataset contains exact mutations, categories, expected outcomes,
severity, and regression-test identifiers. Keep .private/ outside public Git and
reviewer context. This is the first increment, not the final 40-case dataset.

## Verify on Windows

1. Start the existing scorecard-ticket PostgreSQL container if stopped.
2. Run the complete clean suite with TICKET_INTEGRATION=1.
3. Commit the new isolation configuration and harness.
4. Run:

```powershell
python -m backend.scorecard.benchmarking.pilot --dry-run
python -m backend.scorecard.benchmarking.pilot --local-only
```

The harness reads source and tests from the exact Git commit, makes independent
temporary copies, and creates separate randomly named PostgreSQL databases for
each baseline and variant test. Every database is dropped after execution.
It will never operate on DPDP Shield data. The primary ticket database remains
unchanged. A crash may leave only a temporary scorecard_case_ database behind;
do not delete arbitrary volumes to clean up.

A defect counts as verified only when its clean test passes and its variant
produces a real assertion failure (not an import error, unexpected exception,
or skip). Controls require both the selected regression test and the entire ticket-app suite
to pass, without skipped tests.

The private verification report records the exact baseline commit and each
patch hash. It does not contain any AI reviewer results. Reviewers will later
receive only an allowlisted diff and context, not the test code or private report.
The local snapshot is process and database isolated, not an OS-level untrusted
code sandbox. Run only the included synthetic, reviewed mutations.
