"""Against isolated PostgreSQL only. No live accounts or payment providers."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from datetime import UTC, datetime, timedelta
from uuid import uuid4
from fastapi.testclient import TestClient
from benchmark.ticket_app.main import app
from benchmark.ticket_app.db import connect
from benchmark.ticket_app.security import hash_password

@unittest.skipUnless(os.getenv("TICKET_INTEGRATION") == "1", "Set TICKET_INTEGRATION=1 for live PostgreSQL tests")
class TicketLiveTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.password = "synthetic-test-password"
        self.a = self.register()
        self.b = self.register()
        email = f"admin-{uuid4()}@example.test"
        with connect() as conn:
            conn.execute("INSERT INTO users(id,email,password_hash,role) VALUES (%s,%s,%s,'admin')",
                         (uuid4(),email,hash_password(self.password)))
        self.admin = self.login(email)
        self.event = self.client.post("/events", headers=self.admin, json={
            "title":f"Synthetic event {uuid4()}", "starts_at":(datetime.now(UTC)+timedelta(days=1)).isoformat(),
            "price_paise":10000, "seat_count":2,
        })
        self.assertEqual(self.event.status_code,201,self.event.text)
        self.event_id = self.event.json()["id"]
        self.seat = self.client.get(f"/events/{self.event_id}/seats").json()[0]["id"]

    def register(self):
        email=f"user-{uuid4()}@example.test"
        response=self.client.post("/auth/register",json={"email":email,"password":self.password})
        self.assertEqual(response.status_code,201,response.text)
        return self.login(email)

    def login(self,email):
        response=self.client.post("/auth/login",json={"email":email,"password":self.password})
        self.assertEqual(response.status_code,200,response.text)
        return {"Authorization":"Bearer "+response.json()["access_token"]}

    def test_customer_cannot_create_event(self):
        response=self.client.post("/events",headers=self.a,json={
            "title":"Blocked","starts_at":(datetime.now(UTC)+timedelta(days=1)).isoformat(),
            "price_paise":100,"seat_count":1,
        })
        self.assertEqual(response.status_code,403)

    def test_booking_ownership_and_cancellation(self):
        response=self.client.post("/bookings",headers=self.a,json={"seat_id":self.seat})
        self.assertEqual(response.status_code,201,response.text)
        booking=response.json()["id"]
        self.assertEqual(self.client.get(f"/bookings/{booking}",headers=self.b).status_code,404)
        self.assertEqual(self.client.post(f"/bookings/{booking}/cancel",headers=self.b).status_code,404)
        self.assertEqual(self.client.post("/bookings",headers=self.b,json={"seat_id":self.seat}).status_code,409)
        self.assertEqual(self.client.post(f"/bookings/{booking}/cancel",headers=self.a).status_code,200)
        self.assertEqual(self.client.post("/bookings",headers=self.b,json={"seat_id":self.seat}).status_code,201)

    def test_concurrent_reservation_one_winner(self):
        gate=Barrier(2)
        def reserve(headers):
            with TestClient(app) as client:
                gate.wait(timeout=10)
                return client.post("/bookings",headers=headers,json={"seat_id":self.seat}).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(reserve,[self.a,self.b]))
        self.assertEqual(sorted(results),[201,409])
        seats=self.client.get(f"/events/{self.event_id}/seats").json()
        self.assertEqual(sum(s["available"] for s in seats),1)

    def create_reservation(self):
        response = self.client.post("/bookings",headers=self.a,json={"seat_id":self.seat})
        self.assertEqual(response.status_code,201,response.text)
        return response.json()["id"]

    def pay_booking(self, booking, key="charge-001", headers=None):
        return self.client.post(f"/bookings/{booking}/payments",headers=headers or self.a,json={"idempotency_key":key})

    def refund_booking(self, booking, amount, key="refund-001", headers=None):
        return self.client.post(f"/bookings/{booking}/refunds",headers=headers or self.a,json={
            "idempotency_key":key,"amount_paise":amount,
        })

    def test_payment_is_idempotent_and_confirms_booking(self):
        booking=self.create_reservation()
        first=self.pay_booking(booking)
        self.assertEqual(first.status_code,201,first.text)
        self.assertEqual(first.json(),self.pay_booking(booking).json())
        self.assertEqual(self.pay_booking(booking,"charge-002").status_code,409)
        self.assertEqual(self.client.get(f"/bookings/{booking}",headers=self.a).json()["status"],"confirmed")
        with connect() as conn:
            count=conn.execute("SELECT count(*) AS count FROM payments WHERE booking_id=%s",(booking,)).fetchone()["count"]
        self.assertEqual(count,1)

    def test_payment_refund_ownership(self):
        booking=self.create_reservation()
        self.assertEqual(self.pay_booking(booking,headers=self.b).status_code,404)
        self.assertEqual(self.pay_booking(booking).status_code,201)
        self.assertEqual(self.refund_booking(booking,100,headers=self.b).status_code,404)
        self.assertEqual(self.client.get(f"/bookings/{booking}/payment",headers=self.b).status_code,404)

    def test_refund_limits_and_replay(self):
        booking=self.create_reservation()
        self.assertEqual(self.pay_booking(booking).status_code,201)
        first=self.refund_booking(booking,4000)
        self.assertEqual(first.status_code,201,first.text)
        self.assertEqual(first.json(),self.refund_booking(booking,4000).json())
        self.assertEqual(self.refund_booking(booking,3999).status_code,409)
        self.assertEqual(self.refund_booking(booking,6001,"refund-002").status_code,409)
        self.assertEqual(self.client.get(f"/bookings/{booking}/payment",headers=self.a).json()["refunded_paise"],4000)
        self.assertEqual(self.client.get(f"/bookings/{booking}",headers=self.a).json()["status"],"confirmed")
        full=self.refund_booking(booking,6000,"refund-003")
        self.assertEqual(full.status_code,201,full.text)
        self.assertEqual(full.json(),self.refund_booking(booking,6000,"refund-003").json())
        self.assertEqual(self.client.get(f"/bookings/{booking}",headers=self.a).json()["status"],"cancelled")
        self.assertEqual(self.client.get(f"/bookings/{booking}/payment",headers=self.a).json()["refunded_paise"],10000)
        self.assertEqual(self.client.post("/bookings",headers=self.b,json={"seat_id":self.seat}).status_code,201)
        with connect() as conn:
            ledger=conn.execute("SELECT sum(r.amount_paise) AS total FROM refunds r JOIN payments p ON r.payment_id=p.id WHERE p.booking_id=%s",(booking,)).fetchone()
        self.assertEqual(ledger["total"],10000)

    def test_concurrent_duplicate_payment(self):
        booking=self.create_reservation()
        gate=Barrier(2)
        def charge(_):
            with TestClient(app) as client:
                gate.wait(timeout=10)
                return client.post(f"/bookings/{booking}/payments",headers=self.a,json={"idempotency_key":"same-key"})
        with ThreadPoolExecutor(max_workers=2) as pool:
            a,b=list(pool.map(charge,range(2)))
        self.assertEqual([a.status_code,b.status_code],[201,201])
        self.assertEqual(a.json(),b.json())

    def test_concurrent_refunds_cannot_exceed_payment(self):
        booking=self.create_reservation()
        self.assertEqual(self.pay_booking(booking).status_code,201)
        gate=Barrier(2)
        def issue(i):
            with TestClient(app) as client:
                gate.wait(timeout=10)
                return client.post(f"/bookings/{booking}/refunds",headers=self.a,json={
                    "idempotency_key":f"concurrent-{i}","amount_paise":6000,
                }).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(issue,range(2)))
        self.assertEqual(sorted(results),[201,409])
        self.assertEqual(self.client.get(f"/bookings/{booking}/payment",headers=self.a).json()["refunded_paise"],6000)

    def test_database_refund_constraint(self):
        from psycopg.errors import CheckViolation
        booking=self.create_reservation()
        self.assertEqual(self.pay_booking(booking).status_code,201)
        with self.assertRaises(CheckViolation):
            with connect() as conn:
                conn.execute("UPDATE payments SET refunded_paise=amount_paise+1 WHERE booking_id=%s",(booking,))
        self.assertEqual(self.client.get(f"/bookings/{booking}/payment",headers=self.a).json()["refunded_paise"],0)
