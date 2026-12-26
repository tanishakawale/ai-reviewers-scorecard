import unittest
from datetime import UTC, datetime, timedelta
from fastapi.testclient import TestClient
from pydantic import ValidationError
from benchmark.ticket_app.contracts import Credentials, EventCreate
from benchmark.ticket_app.main import app
from benchmark.ticket_app.security import hash_password, verify_password, new_token, token_hash

class TicketUnitTests(unittest.TestCase):
    def test_password_salted_and_verified(self):
        a = hash_password("synthetic-password")
        b = hash_password("synthetic-password")
        self.assertNotEqual(a, b)
        self.assertTrue(verify_password("synthetic-password", a))
        self.assertFalse(verify_password("incorrect", a))

    def test_invalid_hash_rejected(self):
        self.assertFalse(verify_password("password", "malformed"))

    def test_tokens_unique_and_not_stored_plain(self):
        token = new_token()
        self.assertNotEqual(token, new_token())
        self.assertNotEqual(token, token_hash(token))
        self.assertEqual(len(token_hash(token)), 64)

    def test_register_cannot_request_admin(self):
        with self.assertRaises(ValidationError):
            Credentials(email="someone@example.test", password="synthetic-password", role="admin")

    def test_normalized_email(self):
        self.assertEqual(Credentials(email=" A@Example.test ",password="synthetic-password").email,"a@example.test")

    def test_event_validation(self):
        with self.assertRaises(ValidationError):
            EventCreate(title="Sample", starts_at=datetime.now(UTC)+timedelta(days=1), price_paise=-1, seat_count=2)

    def test_unauthenticated_api(self):
        with TestClient(app) as client:
            self.assertEqual(client.get("/bookings").status_code,401)
            self.assertEqual(client.get("/health").status_code,200)
