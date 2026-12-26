# AI Reviewer's Scorecard

A reproducible benchmark for automated AI code reviewers. **Phase 1: repository bootstrap.**
No genuine reviewer measurements exist yet.

## Windows setup (PowerShell)
Extract this archive to F:\\ and open F:\\AI-Reviewers-Scorecard in VS Code.

```powershell
cd F:\AI-Reviewers-Scorecard
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --no-cache-dir -r requirements-dev.txt
python -m pytest -q
python -m uvicorn backend.scorecard.main:app --host 127.0.0.1 --port 8001
```

If Python 3.12 is unavailable, check installed versions with `py -0p` before creating the environment.
Port 8001 avoids the usual 8000 port used by other local projects.
Open http://127.0.0.1:8001/docs and http://127.0.0.1:8001/api/v1/health.
Stop the server with Ctrl+C.

## First commit

```powershell
git init -b main
git add .
git diff --cached --stat
git commit -m "chore: bootstrap scorecard API and test pipeline"
```

## Roadmap

1. Bootstrap API, repository, tests and CI.
2. Clean PostgreSQL ticket application and business invariants.
3. Thirty independent defective scenarios and ten clean controls.
4. Authorized reviewer adapters and structured imports.
5. Auditable matching, adjudication and evaluation metrics.
6. Resumable orchestration and budget enforcement.
7. Controlled context and repetition experiments.
8. Research dashboard and report exports.
9. Documentation and verified final results.

See [architecture](docs/ARCHITECTURE.md). Empty folders represent planned modules, not implemented features.
Dependencies are bounded but not fully locked yet. A lockfile will be produced once the
database and provider integrations are selected.
