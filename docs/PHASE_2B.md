# Phase 2B: simulated payments and refunds

Upgrade in the existing project directory. Keep the existing .env.ticket and
Docker volume. The schema update is additive and safe to rerun against this
synthetic local database.

```powershell
python -m pip install --no-cache-dir -r requirements-ticket.txt
python -m benchmark.ticket_app.init_db
$env:TICKET_INTEGRATION = "1"
python -m pytest -q
```

## Business rules

- A reservation can be paid once. Payment amount comes from the booking, never from the client.
- An identical booking-scoped idempotency key returns the original payment or refund.
- A different key cannot create a second payment; a refund key with a different amount conflicts.
- Partial refunds leave the booking confirmed. A full refund cancels it and frees its seat.
- A refund cannot exceed the outstanding refundable amount. A database CHECK constraint
  protects the payment balance. The ledger and balance update share one transaction.
- All actions require booking ownership. Booking row locks serialize charging, refunding
  and cancellation. No actual external payment provider or card data is involved.
- Tests include racing duplicate payments and overlapping refund requests, rollback on a
  database constraint violation, and a Hypothesis refund arithmetic property.

The original cancel route applies to unpaid reservations; paid bookings use refunds.
Reservation expiry, deployment-grade security and broad property-based coverage remain
future work; before freezing a golden benchmark baseline, verify all live tests and
review the invariants. Tests use synthetic records in a separate local database.
