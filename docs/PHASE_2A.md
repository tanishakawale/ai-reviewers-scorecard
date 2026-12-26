# Phase 2A: clean booking target

This app is separate from the scorecard (port 8001). The ticket target uses 8002 and
a dedicated loopback PostgreSQL service on 55433. Never expose it or use real data.

## PowerShell setup (from project root)

```powershell
python -m pip install --no-cache-dir -r requirements-ticket.txt
python -m benchmark.ticket_app.configure
docker compose --env-file .env.ticket -f compose.ticket.yaml up -d --wait
python -m benchmark.ticket_app.init_db
$env:TICKET_INTEGRATION = "1"
python -m pytest -q
python -m uvicorn benchmark.ticket_app.main:app --host 127.0.0.1 --port 8002
```

Open http://127.0.0.1:8002/docs. To create an optional demo admin, stop the server
and run `python -m benchmark.ticket_app.admin`. Use only a synthetic email and a
unique local password. Test cleanup: test rows remain synthetic in the dedicated
database and have unique emails/event IDs. Do not delete Docker volumes casually.

## Key decisions

- Seat rows are locked in a transaction before checking and reserving. A partial
  unique index protects against two active bookings even if a future writer forgets
  the lock.
- Availability is derived from seats and active bookings, rather than a mutable
  counter that could become negative.
- Ownership is part of the database query; other users receive 404.
- Session tokens are random, hashed at rest and expire after eight hours.
- Passwords are salted and hashed with scrypt; prices use integer paise.
- All SQL input is parameterized. Admin accounts are created locally, not via registration.
- This increment does not yet implement payment, refunds, expiry of reservations,
  full property-based tests, production authentication hardening or migrations beyond
  the initial schema. Phase 2B completes those baseline requirements before bugs are introduced.
