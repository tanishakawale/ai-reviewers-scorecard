# Architecture and trust boundaries

The benchmark platform is separate from the clean synthetic ticket-booking target. No real payments, users or secrets are included in reviewer input.

```mermaid
flowchart TD
    Git["Git baseline tag"] --> Harness["Temporary scenario tree"]
    Truth["Private patches, tests and truth"] --> Harness
    Harness --> DB[("Temporary PostgreSQL database")]
    Harness --> Verification["Private verification receipts"]
    Verification --> Context["Allowlisted diff and source context"]
    Context --> Review["Authorized model adapters"]
    Review --> Ledger[("SQLite job ledger")]
    Review --> Raw["Private normalized receipts"]
    Raw --> Score["Deterministic matcher + adjudication"]
    Truth --> Score
    Score --> Aggregates["Sanitized JSON and CSV"]
    Aggregates --> API["FastAPI dashboard API"]
    API --> UI["React dashboard"]
```

| Component | Implementation | Decision |
| --- | --- | --- |
| Benchmark target | FastAPI, PostgreSQL, psycopg | Real transactions and concurrent calls rather than an in-memory simulator |
| Verification | Git tag, temporary trees and isolated databases | Independent variants; clean pass/defect assertion failure required |
| Review inputs | Fixed A/B/C prompt construction and SHA-256 identities | Prevent accidental answer leakage and enforce controlled comparisons |
| Review adapters | Gemini REST and Groq/OpenRouter chat adapters, manual import and fixtures | Shared Pydantic schema; no commercial-reviewer impersonation |
| Orchestration | Local SQLite ledger, immutable job specs, bounded attempts | Durable reuse, retries and resume without queues or Redis |
| Evaluation | Python deterministic semantic and location rubric, operator adjudication | Explainable strict TP/FP/FN and duplicate handling |
| Analysis | Python aggregation and scenario-cluster bootstrap | Avoid treating repeated runs as independent samples |
| Dashboard | React, TypeScript, Tailwind and Recharts | Read-only actual aggregates; local-only optional private inspection |
| CI | GitHub Actions, pytest, PostgreSQL and npm ci | No live reviewer calls or private benchmark data required |

Privacy: `.private/` and environment files remain ignored. Local-only access,
redacted errors, path checks and the release audit are defense in depth.
The harness restricts inherited environment variables but does not implement
an OS sandbox for arbitrary untrusted executable code.

The original phase documents preserve development milestones and may
describe earlier states. See the root README and final research report for
the release state.
