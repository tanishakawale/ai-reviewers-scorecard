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
