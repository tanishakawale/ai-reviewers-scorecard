import tempfile
import unittest
from pathlib import Path
from backend.scorecard.orchestration.ledger import Ledger,job_id

class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.db=Ledger(Path(self.tmp.name)/"ledger.sqlite3");self.addCleanup(self.db.close)
        self.specs=[{"case":"A","repeat":1},{"case":"B","repeat":1}]
        self.db.plan("pilot",{"model":"mock"},self.specs,1)
        self.a,self.b=map(job_id,self.specs)
    def test_budget_counts_attempts(self):
        attempt=self.db.claim("pilot",self.a)
        self.assertIsNotNone(attempt)
        self.db.finish(attempt,"succeeded","run-a","version")
        self.assertIsNone(self.db.claim("pilot",self.b))
        self.assertEqual(self.db.experiment("pilot")["spent_calls"],1)
    def test_duplicate_global_job(self):
        self.db.plan("second",{"model":"mock"},self.specs,1)
        attempt=self.db.claim("pilot",self.a)
        self.assertIsNone(self.db.claim("second",self.a))
        self.db.finish(attempt,"succeeded","run-a","version")
        self.assertEqual(self.db.jobs("second")[0]["state"],"succeeded")
    def test_adopt_does_not_spend(self):
        self.assertTrue(self.db.adopt(self.a,"existing","v1"))
        self.assertFalse(self.db.adopt(self.b,"existing","v1"))
        self.assertEqual(self.db.experiment("pilot")["spent_calls"],0)
    def test_failed_attempt_consumes_budget(self):
        attempt=self.db.claim("pilot",self.a)
        self.db.finish(attempt,"uncertain",error="timeout")
        self.assertIsNone(self.db.claim("pilot",self.a))
        self.assertEqual(self.db.experiment("pilot")["spent_calls"],1)
    def test_rate_limit_wait(self):
        attempt=self.db.claim("pilot",self.a)
        self.db.finish(attempt,"rate_limited",retry_after=60)
        self.db.extend("pilot",2)
        self.assertIsNone(self.db.claim("pilot",self.a))
    def test_recover_interrupted_not_replayed(self):
        self.db.claim("pilot",self.a)
        self.assertEqual(self.db.recover("pilot"),1)
        self.assertEqual(self.db.jobs("pilot")[0]["state"],"uncertain")
    def test_plan_immutable(self):
        with self.assertRaises(ValueError):self.db.plan("pilot",{"model":"other"},self.specs,1)
    def test_explicit_retry(self):
        attempt=self.db.claim("pilot",self.a)
        self.db.finish(attempt,"uncertain")
        self.db.retry_uncertain("pilot",self.a)
        self.db.extend("pilot",2)
        self.assertIsNotNone(self.db.claim("pilot",self.a))
