# Phase 12 — Local security and release reproducibility

The ticket application is a synthetic research target. The review platform
is a local research workspace, not an authenticated multi-user service.

## Boundaries and safeguards

- Keep the dashboard backend and Vite bound to loopback. Do not expose
  them through public tunnels or deploy private inspection routes.
- Private inspection requires `SCORECARD_PRIVATE_DASHBOARD=1` and a local
  client. Foreign Host and cross-site private requests are rejected.
- Reports and receipts are checked for path escapes. Responses are marked
  non-cacheable; these measures are not a substitute for user authentication.
- Keep API keys, private manifests, mutations, regression answers, raw
  reviewer responses and the execution ledger outside Git. Use the hidden
  key prompts. Do not publish screenshots or terminal logs with credentials.
- Regression subprocesses receive a restricted environment rather than
  inheriting API credentials, proxy settings or caller Python overrides.
  The harness uses temporary source trees and synthetic test data; it is
  **not** a security sandbox for arbitrary untrusted executable code.
- The frozen ticket baseline tag is unchanged. Do not retag it.
- Never deploy intentionally defective versions or connect the benchmark to
  real personal data or real payment systems.

## Release checklist (PowerShell, from repository root)

```powershell
docker compose --env-file .env.ticket -f compose.ticket.yaml up -d --wait --pull never
python -m benchmark.ticket_app.init_db
$env:TICKET_INTEGRATION = "1"
python -m pytest -q --tb=short
cd frontend
npm run build
cd ..
```

Stage only the intended source, documentation, CI and aggregate report files.
Then run:

```powershell
python -m backend.scorecard.security_audit --manifest
git add reports/reproducibility.json
python -m backend.scorecard.security_audit
```

Stop if preflight reports a failure. It scans tracked paths, the index,
working files, recognizable key patterns, current local secret values,
reachable Git history patches, ignore rules and restricted JSON/CSV report
fields. It does not print matching secret values. It is heuristic: encoded,
binary, deleted/unreachable history and other unknown secret formats may
escape detection. It does not scan third-party dependencies. Review the
staged diff manually; if a credential has ever been pushed, revoke/rotate it
and investigate Git history before publishing.

The manifest records SHA-256 digests of nine real aggregate JSON reports and
the frontend lockfile, frozen baseline commit, previous source commit, Python
version and installed dependency versions. Keep the same report files when
verifying these digests; regenerating an experiment may update them. The
manifest is a point-in-time snapshot, not a signed attestation or a complete
cross-platform lockfile.

CI runs backend tests, PostgreSQL integration tests and a locked npm frontend
build. No paid API or private benchmark receipts are required by CI. The
private dataset and live responses remain local; external readers can verify
public aggregates and rerun the clean application/tests, but cannot reproduce
the full benchmark without authorized access to the held-back dataset.
The live model versions and provider serving environments can change.

No new reviewer API calls are needed for this phase.
