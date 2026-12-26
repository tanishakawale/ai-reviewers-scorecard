CREATE TABLE IF NOT EXISTS users (
    id uuid PRIMARY KEY,
    email text NOT NULL UNIQUE CHECK (email = lower(email)),
    password_hash text NOT NULL,
    role text NOT NULL DEFAULT 'customer' CHECK (role IN ('customer','admin'))
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash text PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id uuid PRIMARY KEY,
    title text NOT NULL CHECK (length(title) > 0),
    starts_at timestamptz NOT NULL,
    price_paise bigint NOT NULL CHECK (price_paise > 0)
);
CREATE TABLE IF NOT EXISTS seats (
    id uuid PRIMARY KEY,
    event_id uuid NOT NULL REFERENCES events(id),
    seat_number integer NOT NULL CHECK (seat_number > 0),
    UNIQUE(event_id, seat_number)
);
CREATE TABLE IF NOT EXISTS bookings (
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id),
    seat_id uuid NOT NULL REFERENCES seats(id),
    amount_paise bigint NOT NULL CHECK (amount_paise > 0),
    status text NOT NULL CHECK (status IN ('reserved','confirmed','cancelled')),
    created_at timestamptz NOT NULL DEFAULT now()
);
-- The database is the final arbiter, even if another path forgets to lock.
CREATE UNIQUE INDEX IF NOT EXISTS one_active_booking_per_seat
ON bookings(seat_id) WHERE status IN ('reserved','confirmed');
CREATE INDEX IF NOT EXISTS bookings_by_user ON bookings(user_id);

-- Phase 2B additive migration. Every amount is integral paise.
CREATE TABLE IF NOT EXISTS payments (
    id uuid PRIMARY KEY,
    booking_id uuid NOT NULL UNIQUE REFERENCES bookings(id),
    idempotency_key text NOT NULL CHECK (length(idempotency_key) BETWEEN 8 AND 128),
    amount_paise bigint NOT NULL CHECK (amount_paise > 0),
    refunded_paise bigint NOT NULL DEFAULT 0 CHECK (refunded_paise >= 0 AND refunded_paise <= amount_paise),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS refunds (
    id uuid PRIMARY KEY,
    payment_id uuid NOT NULL REFERENCES payments(id),
    idempotency_key text NOT NULL CHECK (length(idempotency_key) BETWEEN 8 AND 128),
    amount_paise bigint NOT NULL CHECK (amount_paise > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(payment_id, idempotency_key)
);
