# Request pacing

After completing a successful live call, the orchestration CLI can wait before
starting the next call:

```powershell
Start-Sleep -Seconds 60
python -m backend.scorecard.orchestration.cli run --name gptoss-context-pilot --confirm-live --pace-seconds 65
```

The first wait covers a previous rate-limit response. The new flag is an execution
setting, not part of the experiment identity; existing completed jobs are retained.
The wait occurs outside request timing, after result persistence and evaluation.
No automatic retry of 429 or ambiguous outcomes is introduced. Stop if provider
limits recur and inspect the account quota. Do not increase budgets without
checking that account allowances permit the remaining requests. A fixed pace is
not a guarantee against daily or token-based quota exhaustion.
