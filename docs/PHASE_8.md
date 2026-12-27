# Phase 8 — Research dashboard

React, TypeScript, Vite, Tailwind CSS and Recharts consume real local experiment
reports through a read-only FastAPI API. No demonstration metrics appear when
reports are missing.

## Windows (two PowerShell terminals)

Terminal 1, existing project root and activated Python environment:

```powershell
$env:SCORECARD_PRIVATE_DASHBOARD = "1"
python -m uvicorn backend.scorecard.main:app --host 127.0.0.1 --port 8001
```

Terminal 2, frontend directory:

```powershell
cd F:\AI-Reviewers-Scorecard-v0.1\AI-Reviewers-Scorecard\frontend
npm ci --no-audit --no-fund --cache ..\.npm-cache
npm run build
npm run dev
```

Open http://127.0.0.1:5174. The npm cache stays on F:. The Vite dev server proxies
API requests to 8001. Do not expose these servers externally or change the
bind host to 0.0.0.0. Do not deploy private inspection publicly.

The default API exposes aggregate research reports. Private run inspection is
disabled unless explicitly enabled and the request is loopback. In private mode,
authorized local users can inspect the synthetic diffs, ground truth, individual
review findings and adjudication decisions. No API keys are read or displayed.

This is a research workbench, not a production multi-tenant web application;
public deployment would require authentication, authorization and separate
sanitized assets. Currently only Gemini has genuine results, so the dashboard
does not fabricate a multi-reviewer leaderboard. Other reviewer adapters and
access remain to be completed. The npm lockfile supports reproducible installation.
