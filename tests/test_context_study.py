"""Synthetic fixtures only; no live reviews or reports are written."""
import copy
import unittest
from backend.scorecard.evaluation.context_study import CASES,CONDITIONS,REPEATS,build_study

def rows(model):
    out=[]
    for i,case in enumerate(sorted(CASES)):
        control=case in ("SC-005","SC-006")
        for c in CONDITIONS:
            for rep in REPEATS:
                tp=int(not control)
                out.append(dict(run_id=f"{model}-{case}-{c}-{rep}",benchmark_id=case,
                    input_sha256=f"{case}-{c}",baseline_commit="baseline",category="clean" if control else "test",
                    kind="control" if control else "defect",condition=c,repetition=rep,source="live_api",
                    finalized=True,reviewer="fixture-provider",model=model,model_version=model,tp=tp,fp=0,fn=0,
                    finding_count=tp,latency_ms=10,total_tokens=10,cost_usd=None))
    return out

class ContextStudyTests(unittest.TestCase):
    def setUp(self): self.groups={m:rows(m) for m in ("a","b","c")}
    def test_complete_study(self):
        report=build_study(self.groups)
        self.assertEqual(report["reviews"],216)
        self.assertEqual(report["models"][0]["conditions"]["A"]["micro"]["tp"],18)
        self.assertEqual(report["models"][0]["conditions"]["A"]["consistency"]["mean_pairwise_detection_agreement"],1)
        self.assertNotIn("input_sha256",str(report))
        self.assertNotIn("run_id",str(report))
    def test_pending_and_wrong_inputs_rejected(self):
        for key,value in [("finalized",False),("source","simulated_fixture"),("input_sha256","mismatch"),("baseline_commit","different"),("model_version","different")]:
            groups=copy.deepcopy(self.groups);groups["b"][0][key]=value
            with self.assertRaises(ValueError):build_study(groups)
    def test_missing_slot_rejected(self):
        self.groups["b"].pop()
        with self.assertRaises(ValueError):build_study(self.groups)
    def test_duplicate_receipt_rejected(self):
        self.groups["b"][0]["run_id"]=self.groups["a"][0]["run_id"]
        with self.assertRaises(ValueError):build_study(self.groups)
    def test_duplicate_slot_rejected(self):
        self.groups["b"][0]=self.groups["b"][1].copy()
        with self.assertRaises(ValueError):build_study(self.groups)
