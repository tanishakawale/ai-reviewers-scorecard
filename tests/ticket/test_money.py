import unittest
from pydantic import ValidationError
from benchmark.ticket_app.contracts import PaymentCreate, RefundCreate
from benchmark.ticket_app.money import remaining_after_refund

class MoneyTests(unittest.TestCase):
    def test_partial_and_full_balance(self):
        self.assertEqual(remaining_after_refund(100,10,40),50)
        self.assertEqual(remaining_after_refund(100,10,90),0)

    def test_over_refund_rejected(self):
        for amount in (-1,0,91):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                remaining_after_refund(100,10,amount)

    def test_payment_key_validation(self):
        with self.assertRaises(ValidationError):
            PaymentCreate(idempotency_key="short")

    def test_fractional_refund_rejected(self):
        with self.assertRaises(ValidationError):
            RefundCreate(idempotency_key="refund-001",amount_paise=1.5)

try:
    from hypothesis import given, strategies as st
except ImportError:
    class RefundPropertyTests(unittest.TestCase):
        @unittest.skip("Install requirements-ticket.txt for Hypothesis")
        def test_refund_balance_property(self):
            pass
else:
    class RefundPropertyTests(unittest.TestCase):
        @given(st.integers(min_value=1,max_value=100_000_000), st.data())
        def test_refund_balance_property(self, paid, data):
            used=data.draw(st.integers(min_value=0,max_value=paid-1))
            request=data.draw(st.integers(min_value=1,max_value=paid-used))
            remaining=remaining_after_refund(paid,used,request)
            self.assertGreaterEqual(remaining,0)
            self.assertEqual(used+request+remaining,paid)
            with self.assertRaises(ValueError):
                remaining_after_refund(paid,used,paid-used+1)
