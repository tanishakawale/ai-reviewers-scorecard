import unittest
from backend.scorecard.evaluation.experiments import compare,consistency

def row(case,cond,repetition,tp,kind="defect",final=True):
    return {"benchmark_id":case,"condition":cond,"repetition":repetition,"reviewer":"Gemini","model":"test",
            "model_version":"v1","source":"live_api","kind":kind,"category":"authorization" if kind=="defect" else "clean",
            "tp":tp if final else None,"fp":0 if final else None,"fn":int(kind=="defect" and not tp) if final else None,
            "finalized":final,"finding_count":tp,"latency_ms":1,"total_tokens":10,"cost_usd":None}

class ExperimentReportTests(unittest.TestCase):
    def test_compare_only_matched(self):
        rows=[row("x","A",1,1),row("x","B",1,0),row("y","A",1,1)]
        result=compare(rows,["A","B"],4)
        self.assertEqual(result["matched_reviews"],2)
        self.assertEqual(result["conditions"]["A"]["micro"]["tp"],1)
        self.assertFalse(result["complete"])
    def test_pending_excludes_pair(self):
        rows=[row("x","A",1,1),row("x","B",1,0,final=False)]
        self.assertEqual(compare(rows,["A","B"],2)["matched_reviews"],0)
    def test_no_version_pooling(self):
        rows=[row("x","A",1,1),{**row("x","B",1,1),"model_version":"v2"}]
        with self.assertRaises(ValueError):compare(rows,["A","B"],2)
    def test_repeat_consistency(self):
        r=consistency([row("x","A",1,1),row("x","A",2,1),row("x","A",3,0)])
        self.assertAlmostEqual(r["mean_pairwise_detection_agreement"],1/3)
    def test_bootstrap_paired(self):
        rows=[row(case,cond,rep,int(cond=="B")) for case in ("x","y") for cond in ("A","B") for rep in (1,2,3)]
        result=compare(rows,["A","B"],12)
        self.assertTrue(result["complete"])
        self.assertEqual(result["uncertainty"]["paired_changes"]["B-A"]["bootstrap_95_ci"],[1.0,1.0])
    def test_control_not_in_detection_ci(self):
        rows=[row("x","A",1,1),row("control","A",1,0,"control")]
        result=compare(rows,["A"],2)
        self.assertEqual(result["uncertainty"]["defective_case_clusters"],1)
        self.assertEqual(result["conditions"]["A"]["clean_false_alarm_rate"],0)
