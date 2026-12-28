"""Synthetic test fixtures; never exported as benchmark measurements."""
import unittest
import copy
from backend.scorecard.evaluation.leaderboard import make_leaderboard

def rows(model, missed=0):
    records=[]
    for i in range(1,41):
        defect=i<=30
        tp=int(defect and i>missed)
        records.append(dict(benchmark_id=f"SC-{i:03}",input_sha256=f"hash-{i}",baseline_commit="baseline",
            category=f"category-{(i-1)//5}" if defect else "clean",kind="defect" if defect else "control",
            condition="A",repetition=1,source="live_api",finalized=True,reviewer="test-provider",model=model,
            model_version=model,tp=tp,fp=0,fn=int(defect)-tp,finding_count=tp,latency_ms=10,
            total_tokens=5,cost_usd=None))
    return records

class LeaderboardTests(unittest.TestCase):
    def setUp(self):
        self.groups={"a":rows("a"),"b":rows("b",10)}
    def test_paired_review_count_rank_and_unknown_cost(self):
        result=make_leaderboard(self.groups,draws=30)
        self.assertEqual(result["reviews"],80)
        self.assertEqual(result["models"][0]["model"],"a")
        self.assertEqual(result["models"][0]["micro"]["f1"],1)
        self.assertEqual(result["models"][0]["f1_ci95"],[1,1])
        self.assertIsNone(result["models"][0]["total_known_cost_usd"])
        self.assertNotIn("input_sha256",str(result))
    def test_input_hash_mismatch_rejected(self):
        self.groups["b"][0]["input_sha256"]="different"
        with self.assertRaises(ValueError):make_leaderboard(self.groups,draws=10)
    def test_missing_case_rejected(self):
        self.groups["b"].pop()
        with self.assertRaises(ValueError):make_leaderboard(self.groups,draws=10)
    def test_pending_and_fixture_rejected(self):
        for field,value in (("finalized",False),("source","simulated_fixture"),("condition","B"),("repetition",2)):
            groups=copy.deepcopy(self.groups);groups["b"][0][field]=value
            with self.assertRaises(ValueError):make_leaderboard(groups,draws=10)
    def test_duplicate_model_rejected(self):
        with self.assertRaises(ValueError):make_leaderboard({"a":rows("a"),"b":rows("a")},draws=10)
    def test_mixed_versions_rejected(self):
        self.groups["b"][0]["model_version"]="other"
        with self.assertRaises(ValueError):make_leaderboard(self.groups,draws=10)
    def test_baseline_mismatch_rejected(self):
        self.groups["b"][0]["baseline_commit"]="other"
        with self.assertRaises(ValueError):make_leaderboard(self.groups,draws=10)
    def test_bootstrap_reproducibility(self):
        self.assertEqual(make_leaderboard(self.groups,draws=25),make_leaderboard(self.groups,draws=25))
