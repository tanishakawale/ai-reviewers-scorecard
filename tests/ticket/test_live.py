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
