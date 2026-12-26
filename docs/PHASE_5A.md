# Phase 5A — Auditable scoring engine

The evaluation uses the exact audited benchmark ID, baseline commit and input hash.
Each defective case has one annotated injected defect.

- Strong deterministic match: exact normalized relative path, reported proposed
  line within five lines of a changed span, and every case-specific semantic
  evidence group represented in the finding explanation.
- The first match is TP; additional matches of that same defect are duplicates
  excluded from strict precision. Location alone is not sufficient.
- Everything not strongly matched remains pending until human adjudication.
- Human decisions: match, false_positive, partial, valid_unannotated, duplicate,
  with rationale and revision history. A partial is a strict FP, while the
  injected defect remains FN unless another finding fully matches it.
- Valid unannotated issues are recorded separately, excluded from primary strict
  metrics. Clean controls have no injected defect; any reported issue is an
  alarm, and a human must decide whether it is false or valid unannotated.
- No final metrics for a run with pending findings. Empty real reviews on a
  defective case are FN; empty clean reviews are not false alarms.
- The aggregate groups by provider, requested model, returned model version,
  context condition, and live/manual provenance, with fixture results excluded.
  Micro scores pool TP/FP/FN. Macro scores average defined per-defect-category
  metrics equally. Undefined denominators are null, not silently set to zero.
- Latency P95 uses nearest rank. Cost remains null when unmeasured.

The rubric is conservative and heuristic, not a proof of semantic correctness.
Human review of auto-matches is still recommended before publishing claims.
Coverage and pending runs must accompany every score.

```powershell
python -m pytest -q
python -m backend.scorecard.evaluation.cli score --run 749e2410547f4c1796c18721099e107b
python -m backend.scorecard.evaluation.cli summary
```

Pending finding example (only after reading and checking the actual finding):
```powershell
python -m backend.scorecard.evaluation.cli adjudicate --run RUN_ID --finding 0 --decision false_positive --reason "Explain evidence"
```

Private matching rubrics and adjudication receipts never enter model inputs.
