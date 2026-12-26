import json
import unittest
import httpx
from backend.scorecard.reviewers.context import build_prompt
from backend.scorecard.reviewers.contracts import ReviewInput
from backend.scorecard.reviewers.gemini import GeminiReviewer, ReviewError, list_models

class ReviewerTests(unittest.TestCase):
    def setUp(self):
        self.input=ReviewInput(benchmark_id="SC-test",baseline_commit="abc",condition="A",
                               prompt="synthetic diff",input_sha256="hash")

    def test_context_conditions(self):
        allowed={"benchmark/ticket_app/main.py":"source body"}
        a=build_prompt("diff", "A", allowed)
        b=build_prompt("diff", "B", allowed)
        c=build_prompt("diff", "C", allowed)
        self.assertNotIn("source body",a)
        self.assertIn("source body",b)
        self.assertNotIn("Business invariants:",b)
        self.assertIn("Business invariants:",c)

    def test_private_context_rejected(self):
        with self.assertRaises(ValueError):
            build_prompt("diff","B",{".private/dataset/pilot.json":"secret answer"})

    def test_mocked_live_response(self):
        def handler(request):
            self.assertEqual(request.headers["x-goog-api-key"],"mock-key")
            self.assertNotIn("mock-key",str(request.url))
            self.assertIn("synthetic diff",request.content.decode())
            return httpx.Response(200,json={"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":json.dumps({"findings":[]})}]}}],
                                            "modelVersion":"test-v1","usageMetadata":{"totalTokenCount":42}})
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result=GeminiReviewer("mock-key","gemini-test",client).review(self.input)
        self.assertEqual(result.findings,[])
        self.assertEqual(result.model_version,"test-v1")
        self.assertEqual(result.total_tokens,42)
        self.assertEqual(result.source,"live_api")
        self.assertIsNone(result.cost_usd)

    def test_bad_response_not_empty_review(self):
        with httpx.Client(transport=httpx.MockTransport(lambda _:httpx.Response(200,json={"candidates":[]}))) as client:
            with self.assertRaises(ReviewError):
                GeminiReviewer("mock-key","gemini-test",client).review(self.input)

    def test_rate_limit_redaction(self):
        with httpx.Client(transport=httpx.MockTransport(lambda _:httpx.Response(429,json={"detail":"mock-key"}))) as client:
            with self.assertRaises(ReviewError) as e:
                GeminiReviewer("mock-key","gemini-test",client).review(self.input)
            self.assertNotIn("mock-key",str(e.exception))

    def test_models_listing(self):
        with httpx.Client(transport=httpx.MockTransport(lambda _:httpx.Response(200,json={"models":[
            {"name":"models/gemini-test","supportedGenerationMethods":["generateContent"]},
            {"name":"models/embedding","supportedGenerationMethods":["embedContent"]}]}))) as client:
            self.assertEqual(list_models("mock-key",client),["gemini-test"])

    def test_malformed_findings_rejected(self):
        with httpx.Client(transport=httpx.MockTransport(lambda _:httpx.Response(200,json={"candidates":[
            {"finishReason":"STOP","content":{"parts":[{"text":"{\"findings\":[{\"line\":0}]}"}]}}]}))) as client:
            with self.assertRaises(ReviewError):
                GeminiReviewer("mock-key","gemini-test",client).review(self.input)
