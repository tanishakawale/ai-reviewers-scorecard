import unittest
from types import SimpleNamespace
from backend.scorecard.evaluation.release_report import cost_tokens, estimate, validate_overlap, MODELS

def receipt(key, inp=100, out=20, thinking=5, total=120):
    name,version=MODELS[key][:2]
    return SimpleNamespace(model=name,model_version=version,input_tokens=inp,output_tokens=out,
                           thinking_tokens=thinking,total_tokens=total)

class ReleaseReportTests(unittest.TestCase):
    def test_gemini_thought_tokens_counted_once(self):
        self.assertEqual(cost_tokens(receipt("gemini",total=125),"gemini"),(100,25))

    def test_groq_reasoning_not_double_counted(self):
        self.assertEqual(cost_tokens(receipt("gptoss"),"gptoss"),(100,20))

    def test_missing_or_mismatched_telemetry(self):
        self.assertIsNone(cost_tokens(receipt("gemini",total=120),"gemini"))
        self.assertIsNone(cost_tokens(receipt("qwen",inp=None),"qwen"))
        self.assertIsNone(cost_tokens(receipt("qwen"),"gptoss"))

    def test_cost_estimate(self):
        rec=receipt("gptoss")
        data,n=estimate([(None,rec,None)],"gptoss",90)
        self.assertEqual(n,1)
        self.assertAlmostEqual(data["usd_per_review"],(100*.33+20*.71)/1e6)
        self.assertAlmostEqual(data["inr_per_1000_reviews"],data["usd_per_review"]*90000)

    def test_incomplete_coverage_not_extrapolated(self):
        result,n=estimate([(None,receipt("qwen"),None),(None,receipt("qwen",total=None),None)],"qwen",90)
        self.assertIsNone(result)
        self.assertEqual(n,1)

    @staticmethod
    def groups():
        def row(case,condition,repeat):
            spec={"benchmark_id":str(case),"condition":condition,"repetition":repeat}
            return spec,SimpleNamespace(run_id=f"{case}-{condition}-{repeat}"),None
        full=[row(case,"A",1) for case in range(40)]
        ctx=[row(case,c,r) for case in range(8) for c in "ABC" for r in (1,2,3)]
        return full,ctx

    def test_overlap(self):
        full,ctx=self.groups()
        self.assertEqual(len(validate_overlap(full,ctx)),104)

    def test_duplicate_and_wrong_overlap_rejected(self):
        full,ctx=self.groups()
        with self.assertRaises(ValueError): validate_overlap(full,ctx[:-1]+[ctx[0]])
        ctx[0][1].run_id="different"
        with self.assertRaises(ValueError): validate_overlap(full,ctx)

    def test_render_with_synthetic_aggregate_reports(self):
        from tests.test_leaderboard import rows as full_rows
        from tests.test_context_study import rows as context_rows
        from backend.scorecard.evaluation.leaderboard import make_leaderboard
        from backend.scorecard.evaluation.context_study import build_study
        from backend.scorecard.evaluation.release_report import render
        rank=make_leaderboard({k:full_rows(k,i) for i,k in enumerate(MODELS)},draws=10)
        study=build_study({k:context_rows(k) for k in MODELS})
        report=render("fixture-baseline",rank,study,[],90,312)
        self.assertIn("312 unique successful live reviews",report)
        self.assertIn("Hypothetical paid-tier estimate",report)
        self.assertIn("not a verified exchange rate",report)
        self.assertNotIn("fixture-provider",report)
