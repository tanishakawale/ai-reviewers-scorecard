"""Independent clean ticket-booking target. Only synthetic local data."""
from uuid import UUID, uuid4
from datetime import UTC, datetime
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from .contracts import BookingCreate, Credentials, EventCreate, PaymentCreate, RefundCreate
from .money import remaining_after_refund
from .db import connect
from .security import hash_password, new_token, token_hash, verify_password

app = FastAPI(title="Ticket Benchmark — Clean Target", version="0.3.0")
bearer = HTTPBearer(auto_error=False)
# Same expensive password check for missing accounts; reduces username enumeration.
DUMMY_HASH = hash_password("not-an-actual-account-password")

def current_user(auth: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if auth is None or len(auth.credentials) > 256:
        raise HTTPException(401, "Authentication required")
    with connect() as conn:
        user = conn.execute(
            "SELECT u.id,u.email,u.role FROM sessions s JOIN users u ON u.id=s.user_id "
            "WHERE s.token_hash=%s AND s.expires_at>now()", (token_hash(auth.credentials),)
        ).fetchone()
    if not user:
        raise HTTPException(401, "Invalid or expired session")
    return user

def admin_user(user=Depends(current_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "Admin required")
    return user

@app.get("/health")
def health():
    return {"status":"ok", "service":"ticket-benchmark"}

@app.post("/auth/register", status_code=201)
def register(data: Credentials):
    with connect() as conn:
        user = conn.execute(
            "INSERT INTO users(id,email,password_hash) VALUES (%s,%s,%s) "
            "ON CONFLICT(email) DO NOTHING RETURNING id,email,role",
            (uuid4(), data.email, hash_password(data.password)),
        ).fetchone()
        if not user:
            raise HTTPException(409, "Email already registered")
        return user

@app.post("/auth/login")
def login(data: Credentials):
    with connect() as conn:
        user = conn.execute("SELECT id,password_hash FROM users WHERE email=%s", (data.email,)).fetchone()
        valid = verify_password(data.password, user["password_hash"] if user else DUMMY_HASH)
        if not valid or not user:
            raise HTTPException(401, "Invalid credentials")
        token = new_token()
        conn.execute("INSERT INTO sessions VALUES (%s,%s,now()+interval '8 hours')", (token_hash(token), user["id"]))
        return {"access_token": token, "token_type": "bearer"}

@app.post("/events", status_code=201)
def create_event(data: EventCreate, _=Depends(admin_user)):
    with connect() as conn:
        event_id = uuid4()
        conn.execute("INSERT INTO events VALUES (%s,%s,%s,%s)", (event_id,data.title,data.starts_at,data.price_paise))
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO seats VALUES (%s,%s,%s)", [(uuid4(),event_id,i) for i in range(1,data.seat_count+1)])
        return {"id":event_id, "title":data.title, "seat_count":data.seat_count}

@app.get("/events")
def list_events():
    with connect() as conn:
        return conn.execute(
            "SELECT e.id,e.title,e.starts_at,e.price_paise,count(s.id) AS seat_count,"
            "count(s.id) FILTER (WHERE b.id IS NULL) AS available_count "
            "FROM events e LEFT JOIN seats s ON s.event_id=e.id LEFT JOIN bookings b "
            "ON b.seat_id=s.id AND b.status IN ('reserved','confirmed') "
            "WHERE e.starts_at>now() GROUP BY e.id ORDER BY e.starts_at"
        ).fetchall()

@app.get("/events/{event_id}/seats")
def list_seats(event_id: UUID):
    with connect() as conn:
        if not conn.execute("SELECT id FROM events WHERE id=%s",(event_id,)).fetchone():
            raise HTTPException(404, "Event not found")
        return conn.execute(
            "SELECT s.id,s.seat_number,(b.id IS NULL) AS available "
            "FROM seats s LEFT JOIN bookings b ON b.seat_id=s.id AND b.status IN ('reserved','confirmed') "
            "WHERE s.event_id=%s ORDER BY s.seat_number",(event_id,)
        ).fetchall()

@app.post("/bookings", status_code=201)
def reserve(data: BookingCreate, user=Depends(current_user)):
    with connect() as conn:
        # Lock the existing seat row, not a nonexistent booking row.
        seat = conn.execute(
            "SELECT s.id,e.price_paise,e.starts_at FROM seats s JOIN events e ON e.id=s.event_id "
            "WHERE s.id=%s FOR UPDATE OF s", (data.seat_id,)
        ).fetchone()
        if not seat:
            raise HTTPException(404, "Seat not found")
        if seat["starts_at"] <= datetime.now(UTC):
            raise HTTPException(409, "Event already started")
        if conn.execute(
            "SELECT id FROM bookings WHERE seat_id=%s AND status IN ('reserved','confirmed')",(data.seat_id,)
        ).fetchone():
            raise HTTPException(409, "Seat unavailable")
        return conn.execute(
            "INSERT INTO bookings(id,user_id,seat_id,amount_paise,status) VALUES (%s,%s,%s,%s,'reserved') "
            "RETURNING id,user_id,seat_id,amount_paise,status",
            (uuid4(),user["id"],data.seat_id,seat["price_paise"])
        ).fetchone()

@app.get("/bookings")
def list_bookings(user=Depends(current_user)):
    with connect() as conn:
        return conn.execute(
            "SELECT id,seat_id,amount_paise,status,created_at FROM bookings WHERE user_id=%s ORDER BY created_at DESC",
            (user["id"],)
        ).fetchall()

@app.get("/bookings/{booking_id}")
def get_booking(booking_id: UUID, user=Depends(current_user)):
    with connect() as conn:
        result = conn.execute(
            "SELECT id,seat_id,amount_paise,status,created_at FROM bookings WHERE id=%s AND user_id=%s",
            (booking_id,user["id"])
        ).fetchone()
        if not result:
            raise HTTPException(404, "Booking not found")
        return result

@app.post("/bookings/{booking_id}/cancel")
def cancel(booking_id: UUID, user=Depends(current_user)):
    with connect() as conn:
        booking = conn.execute(
            "SELECT id,status FROM bookings WHERE id=%s AND user_id=%s FOR UPDATE",
            (booking_id,user["id"])
        ).fetchone()
        if not booking:
            raise HTTPException(404, "Booking not found")
        if booking["status"] == "cancelled":
            return booking
        if booking["status"] != "reserved":
            raise HTTPException(409, "Confirmed bookings require a refund")
        return conn.execute(
            "UPDATE bookings SET status='cancelled' WHERE id=%s RETURNING id,status",(booking_id,)
        ).fetchone()

def lock_owned_booking(conn, booking_id, user_id):
    """Serialize all payment/refund/cancel operations on the same booking."""
    row = conn.execute(
        "SELECT b.id,b.amount_paise,b.status,e.starts_at FROM bookings b "
        "JOIN seats s ON s.id=b.seat_id JOIN events e ON e.id=s.event_id "
        "WHERE b.id=%s AND b.user_id=%s FOR UPDATE OF b", (booking_id,user_id)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Booking not found")
    return row

@app.post("/bookings/{booking_id}/payments", status_code=201)
def pay(booking_id: UUID, data: PaymentCreate, user=Depends(current_user)):
    """Simulate one successful payment. No gateway, financial details, or real money."""
    with connect() as conn:
        booking = lock_owned_booking(conn, booking_id, user["id"])
        previous = conn.execute(
            "SELECT id,booking_id,amount_paise,idempotency_key FROM payments WHERE booking_id=%s",
            (booking_id,)
        ).fetchone()
        if previous:
            if previous["idempotency_key"] != data.idempotency_key:
                raise HTTPException(409, "Booking already paid with a different key")
            return {k:v for k,v in previous.items() if k != "idempotency_key"}
        if booking["status"] != "reserved" or booking["starts_at"] <= datetime.now(UTC):
            raise HTTPException(409, "Booking cannot be paid")
        payment = conn.execute(
            "INSERT INTO payments(id,booking_id,idempotency_key,amount_paise) VALUES (%s,%s,%s,%s) "
            "RETURNING id,booking_id,amount_paise",
            (uuid4(),booking_id,data.idempotency_key,booking["amount_paise"])
        ).fetchone()
        conn.execute("UPDATE bookings SET status='confirmed' WHERE id=%s", (booking_id,))
        return payment

@app.get("/bookings/{booking_id}/payment")
def get_payment(booking_id: UUID, user=Depends(current_user)):
    with connect() as conn:
        result=conn.execute(
            "SELECT p.id,p.booking_id,p.amount_paise,p.refunded_paise FROM payments p "
            "JOIN bookings b ON b.id=p.booking_id WHERE b.id=%s AND b.user_id=%s",(booking_id,user["id"])
        ).fetchone()
        if not result:
            raise HTTPException(404, "Payment not found")
        return result

@app.post("/bookings/{booking_id}/refunds", status_code=201)
def refund(booking_id: UUID, data: RefundCreate, user=Depends(current_user)):
    """Return a partial or full simulated refund with a booking-scoped request key."""
    with connect() as conn:
        booking = lock_owned_booking(conn, booking_id, user["id"])
        payment = conn.execute(
            "SELECT id,amount_paise,refunded_paise FROM payments WHERE booking_id=%s FOR UPDATE",
            (booking_id,)
        ).fetchone()
        if not payment:
            raise HTTPException(409, "Booking has no payment")
        previous = conn.execute(
            "SELECT id,payment_id,amount_paise FROM refunds WHERE payment_id=%s AND idempotency_key=%s",
            (payment["id"],data.idempotency_key)
        ).fetchone()
        if previous:
            if previous["amount_paise"] != data.amount_paise:
                raise HTTPException(409, "Idempotency key reused with a different amount")
            return previous
        if booking["status"] != "confirmed":
            raise HTTPException(409, "Booking cannot be refunded")
        try:
            remaining = remaining_after_refund(payment["amount_paise"],payment["refunded_paise"],data.amount_paise)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        result = conn.execute(
            "INSERT INTO refunds(id,payment_id,idempotency_key,amount_paise) VALUES (%s,%s,%s,%s) "
            "RETURNING id,payment_id,amount_paise",
            (uuid4(),payment["id"],data.idempotency_key,data.amount_paise)
        ).fetchone()
        conn.execute(
            "UPDATE payments SET refunded_paise=refunded_paise+%s WHERE id=%s",
            (data.amount_paise,payment["id"])
        )
        if remaining == 0:
            conn.execute("UPDATE bookings SET status='cancelled' WHERE id=%s", (booking_id,))
        return result
