# AI Reviewer's Scorecard

**Automated benchmarking and evaluation of AI code-review configurations**

A research-oriented engineering project that measures how reliably AI models detect verified software defects. It combines a realistic PostgreSQL ticket-booking target, isolated regression-tested variants, live reviewer adapters, an auditable evaluator and a React research dashboard.

## Verified results

The full diff-only experiment evaluated 40 independent scenarios (30 defects and 10 clean controls) for each model. The repeated context experiment evaluated eight shared scenarios under three context conditions, three repetitions and three models. Across both experiments, 312 unique live reviews were collected (24 shared receipts are counted once).

| Configuration | True positives | False positives | Missed defects | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-OSS 120B (Groq) | 29 | 2 | 1 | 93.5% | 96.7% | 95.1% |
| Gemini 3.5 Flash-Lite | 22 | 2 | 8 | 91.7% | 73.3% | 81.5% |
| Qwen 3.8 27B (Groq) | 15 | 1 | 15 | 93.8% | 50.0% | 65.2% |

Context study strict micro F1 (six defective and two clean scenarios, three repeats):

| Model | A — Diff | B — Source context | C — Architecture + invariants |
| --- | ---: | ---: | ---: |
| GPT-OSS 120B | 100.0% | 100.0% | 100.0% |
| Gemini 3.5 Flash-Lite | 76.5% | 88.2% | 77.4% |
| Qwen 3.8 27B | 75.9% | 83.9% | 90.9% |

Additional context did not universally improve detection. This is a small synthetic study, not evidence of general-purpose superiority. Models are custom-prompted configurations, not official commercial PR-review products. Two models use the same Groq API; OpenRouter trials did not produce successful live results and are excluded.

- [Final research report](docs/RESEARCH_REPORT.md): methodology, confidence intervals, category results, latency and estimated paid-tier cost.
- [Dataset verification](reports/dataset_verification.json)
- [Leaderboard](reports/leaderboard.json) · [CSV](reports/leaderboard.csv)
- [Context study](reports/context-study.json) · [CSV](reports/context-study.csv)
- [Reproducibility manifest](reports/reproducibility.json)
- [Architecture](docs/ARCHITECTURE.md) · [Security boundaries](docs/SECURITY.md)

## Architecture

```mermaid
flowchart LR
    Base["Frozen clean ticket app"] --> Verify["Isolated regression verification"]
    Private["Private mutations and truth"] --> Verify
    Verify --> Input["Allowlisted diff / context"]
    Input --> Review["Gemini / Groq adapters"]
    Review --> Ledger["SQLite run ledger + local receipts"]
    Ledger --> Score["Deterministic matching + adjudication"]
    Private --> Score
    Score --> Aggregate["Sanitized JSON / CSV"]
    Aggregate --> API["FastAPI"]
    API --> UI["React + Recharts"]
```

PostgreSQL stores synthetic booking data. SQLite tracks review jobs locally. Git freezes the target baseline; GitHub Actions runs automated tests and the frontend build. Intentionally defective variants are never deployed.

## Run locally (Windows PowerShell)

From a directory on F: with sufficient space:

```powershell
git clone https://github.com/tanishakawale/ai-reviewers-scorecard.git
cd ai-reviewers-scorecard
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --no-cache-dir -r requirements-ticket.txt
python -m pytest -q
```

Access to the repository must be authorized if it is private. Use Python 3.12, Node.js 22 and Docker Desktop. For the PostgreSQL integration tests:

```powershell
python -m benchmark.ticket_app.configure
docker compose --env-file .env.ticket -f compose.ticket.yaml up -d --wait
python -m benchmark.ticket_app.init_db
$env:TICKET_INTEGRATION = "1"
python -m pytest -q --tb=short
```

The clean ticket application's optional local API is at port 8002:
`python -m uvicorn benchmark.ticket_app.main:app --host 127.0.0.1 --port 8002`.
Use synthetic accounts and simulated payments only. See [ticket setup](docs/PHASE_2A.md).

### Research dashboard

Terminal 1 (activated environment, repository root):

```powershell
python -m uvicorn backend.scorecard.main:app --host 127.0.0.1 --port 8001
```

Terminal 2 (repository root):

```powershell
cd frontend
npm ci --no-audit --no-fund --cache ..\.npm-cache
npm run build
npm run dev
```

Open http://127.0.0.1:5174. The dashboard displays actual saved aggregate reports; missing results are not fabricated. API documentation: http://127.0.0.1:8001/docs. Private inspection is disabled by default and requires authorized access to local receipts plus the explicit local-only mode in [dashboard setup](docs/PHASE_8.md).

### Reproduction boundaries

Anyone with the public repository can run clean tests, fixture-based unit tests, the dashboard over committed aggregates and the security preflight. Authorized researchers with the private benchmark pack can verify all 40 patches and replay the evaluation from saved receipts without API calls (see phase documents). Exact mutations, confidential ground truth, raw receipts and credentials are not part of the release. They are necessary for full dataset and review-level reproduction. No external user can independently validate the complete benchmark from aggregate reports alone.

For the dataset owner, with the existing local private ledger and manifest:

```powershell
python -m backend.scorecard.evaluation.release_report --usd-inr 90
```

This rechecks report digests, saved receipt identities, overlap, and aggregate scores, then builds the research report. The INR conversion is an illustrative assumption, not live FX. Paid-tier estimates are not measured invoices; unknown actual costs remain unknown.

See [release checklist](docs/RELEASE.md).

## Design decisions

- One injected defect per variant; six defect categories plus clean controls.
- Real database transactions, row locking, idempotency and integer-paise money arithmetic in the clean target.
- Regression tests verify behavioral defects before any reviewer receives a prompt.
- Independent reviewer adapters, structured import and clearly labeled simulated fixtures.
- Duplicate findings and ambiguous matches handled explicitly; strict audited precision/recall/F1.
- Durable resume, bounded API attempts, pacing and explicit acknowledgment of uncertain requests.
- Scenario-cluster bootstrap, paired comparisons, and no pooling of overlapping experiment slots.
- No public vulnerable deployment, real customer data, or API credentials in Git.

## Limitations

The benchmark covers one synthetic application. Private artifacts prevent unrestricted independent replication; model versions and provider infrastructure may change. Adjudication was AI-assisted rather than independently blinded. The dashboard is a local research tool, not authenticated multi-user software. Git PR automation, complete public dataset release, broader sandboxing and integrations with commercial review products remain future work.

## Project structure

```text
backend/scorecard/
  api/              read-only dashboard and health endpoints
  benchmarking/     isolated verification and dataset audit
  reviewers/        normalized provider adapters and input context
  evaluation/       rubric, aggregates, statistics and release report
  orchestration/    SQLite ledger, execution budgets and resume
benchmark/ticket_app/ clean FastAPI/PostgreSQL target
frontend/            React/TypeScript/Tailwind/Recharts dashboard
tests/               unit, integration and property-based tests
reports/             sanitized evaluation evidence
docs/                methodology, security and phase records
.github/workflows/   backend, database and frontend CI
.private/            LOCAL ONLY: withheld dataset and review evidence
```
