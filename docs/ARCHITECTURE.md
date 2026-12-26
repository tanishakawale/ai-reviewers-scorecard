# Architecture and trust boundaries

The benchmark platform and its ticket-booking target are separate applications.
The target will use synthetic accounts and simulated payments exclusively.

```mermaid
flowchart TD
    UI[React dashboard] --> API[FastAPI scorecard]
    API --> DB[(Scorecard database)]
    API --> O[Run orchestrator]
    O --> S[Isolated scenario checkout]
    S --> B[Ticket application test database]
    O --> R[Reviewer adapter]
    R --> F[Normalized findings]
    F --> E[Evaluation engine]
    G[Private ground truth] --> E
    E --> DB
    DB --> P[Reports]
```

Planned modules:
- **api**: REST contracts and experiment queries.
- **reviewers**: independent provider adapters, import adapter, and labeled fixture adapter.
- **evaluation**: deterministic location/category matching, deduplication, adjudication and metrics.
- **orchestration**: immutable run IDs, context construction, retries, budget limits and resume.
- **storage**: persistent run ledger and audit records.
- **benchmark**: clean baseline, independent scenario patches and clean controls.

Ground truth and regression tests must never enter reviewer context. Use a private directory
outside the reviewer checkout, build an explicit allowlist of input files, and test the
context builder for leaks. The git ignore rule is only defense in depth. Vulnerable
scenarios must never be publicly deployed. Application and evaluation storage must remain
separate logically, even if the same local PostgreSQL service hosts separate databases.

Only a liveness API exists in Phase 1. No reviewer API, scoring results, or database
integration is implemented yet.
