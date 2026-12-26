import unittest
from backend.scorecard.reviewers.contracts import Finding, ReviewResult
from backend.scorecard.evaluation.engine import changed_lines, evaluate, metrics
from backend.scorecard.evaluation.summary import aggregate

class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.case={"id":"SC-test","kind":"defect","category":"authorization","file":"benchmark/ticket_app/main.py"}
        self.spans=[(124,125)]
        self.groups=[["ownership","user_id","idor"],["other user","unauthorized"]]
    def result(self,findings,source="live_api"):
        return ReviewResult(run_id="sample",benchmark_id="SC-test",baseline_commit="abc",
             condition="A",input_sha256="test",reviewer="Test",model="test",source=source,findings=findings)
    def finding(self,line=124,text="Missing user_id lets other users see bookings."):
        return Finding(file=self.case["file"],line=line,severity="high",description=text,suggested_fix="Restore ownership check.")
    def score(self,findings,manual=None):
        return evaluate(self.result(findings),self.case,self.spans,self.groups,manual)
    def test_match(self):
        r=self.score([self.finding()])
        self.assertEqual((r["tp"],r["fp"],r["fn"]),(1,0,0))
        self.assertEqual(r["metrics"]["f1"],1)
    def test_duplicate(self):
        r=self.score([self.finding(),self.finding()])
        self.assertEqual(r["tp"],1);self.assertEqual(r["duplicates"],1)
    def test_no_findings_miss(self):
        r=self.score([])
        self.assertEqual(r["fn"],1);self.assertEqual(r["metrics"]["recall"],0)
    def test_location_only_pending(self):
        r=self.score([self.finding(text="Use better names.")])
        self.assertFalse(r["finalized"]);self.assertIsNone(r["metrics"])
    def test_outside_location_pending(self):
        self.assertFalse(self.score([self.finding(line=2)])["finalized"])
    def test_manual_fp(self):
        r=self.score([self.finding(text="Unrelated claim")],{"0":{"decision":"false_positive","reason":"No evidence"}})
        self.assertEqual((r["tp"],r["fp"],r["fn"]),(0,1,1))
    def test_partial_counts_strictly(self):
        r=self.score([self.finding(text="Suspicious")],{"0":{"decision":"partial","reason":"Incomplete explanation"}})
        self.assertEqual(r["partial"],1);self.assertEqual(r["fp"],1);self.assertEqual(r["fn"],1)
    def test_clean_no_finding(self):
        r=evaluate(self.result([]),{**self.case,"kind":"control","category":"clean"},[],[])
        self.assertEqual((r["tp"],r["fp"],r["fn"]),(0,0,0));self.assertIsNone(r["metrics"]["precision"])
    def test_clean_finding_requires_adjudication(self):
        r=evaluate(self.result([self.finding()]),{**self.case,"kind":"control","category":"clean"},[],[])
        self.assertEqual(r["pending"],1)
    def test_aggregate_excludes_fixtures_pending(self):
        a=self.score([self.finding()]);b=self.score([self.finding(text="ambiguous")])
        c={**a,"source":"simulated_fixture"}
        g=aggregate([a,b,c])[0]
        self.assertEqual(g["finalized_runs"],1);self.assertEqual(g["pending_runs"],1)
        self.assertEqual(g["micro"]["tp"],1)
    def test_deleted_line_anchor(self):
        self.assertEqual(changed_lines("a\nb\nc\n","a\nc\n"),[(2,2)])
    def test_undefined_metrics(self):
        self.assertEqual(metrics(0,0,0),{"precision":None,"recall":None,"f1":None})
