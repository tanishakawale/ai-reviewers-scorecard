import json
import unittest
from unittest.mock import patch
import httpx
from backend.scorecard.reviewers.chat import ChatReviewer, list_chat_models, model_id
from backend.scorecard.reviewers.gemini import ReviewError
from backend.scorecard.reviewers.contracts import ReviewInput
from backend.scorecard.orchestration.cli import same, make_specs

class ChatReviewerTests(unittest.TestCase):
    def setUp(self):
        self.input=ReviewInput(benchmark_id="SC-001",baseline_commit="abc",condition="A",
                               prompt="Synthetic diff",input_sha256="hash")

    def response(self,model,**kwargs):
        return {"model":model,"id":"test-id","choices":[{"finish_reason":"stop","message":{
            "content":json.dumps({"findings":[]})}}],"usage":{"prompt_tokens":15,"completion_tokens":3,
            "total_tokens":18},**kwargs}

    def test_groq_request_and_receipt(self):
        model="openai/gpt-oss-120b"
        def handler(req):
            self.assertEqual(str(req.url),"https://api.groq.com/openai/v1/chat/completions")
            self.assertEqual(req.headers["authorization"],"Bearer mock")
            body=json.loads(req.content)
            self.assertEqual(body["messages"],[{"role":"user","content":self.input.prompt}])
            self.assertTrue(body["response_format"]["json_schema"]["strict"])
            self.assertNotIn("tools",body)
            return httpx.Response(200,json=self.response(model))
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            r=ChatReviewer("groq","mock",model,client).review(self.input)
        self.assertEqual(r.reviewer,"Groq (custom code-review prompt)")
        self.assertEqual(r.total_tokens,18)
        self.assertIsNone(r.cost_usd)
        self.assertEqual(r.input_sha256,self.input.input_sha256)

    def test_openrouter_free_routing(self):
        model="test/model:free"
        def handler(req):
            body=json.loads(req.content)
            self.assertEqual(body["model"],model)
            self.assertFalse(body["provider"]["allow_fallbacks"])
            self.assertEqual(body["provider"]["max_price"]["completion"],0)
            return httpx.Response(200,json=self.response("test/model",provider="test-route",usage={"cost":0}))
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            r=ChatReviewer("openrouter","mock",model,client).review(self.input)
        self.assertEqual(r.cost_usd,0)
        self.assertIn("test-route",r.model_version)

    def test_openrouter_paid_model_rejected(self):
        for model in ("test/model","openrouter/free"):
            with self.assertRaises(ValueError):model_id("openrouter",model)

    def test_model_list_filters(self):
        rows=[{"id":"test/free:free","pricing":{"prompt":"0","completion":"0"},"supported_parameters":["structured_outputs"]},
              {"id":"test/paid:free","pricing":{"prompt":"1","completion":"0"},"supported_parameters":["structured_outputs"]},
              {"id":"test/no-schema:free","pricing":{"prompt":"0","completion":"0"},"supported_parameters":[]} ]
        with httpx.Client(transport=httpx.MockTransport(lambda _:httpx.Response(200,json={"data":rows}))) as client:
            self.assertEqual(list_chat_models("openrouter","mock",client),["test/free:free"])

    def test_malformed_or_wrong_model_or_incomplete_rejected(self):
        model="test/model"
        wrong=self.response("test/other")
        partial=self.response(model);partial["choices"][0]["finish_reason"]="length"
        malformed=self.response(model);malformed["choices"][0]["message"]["content"]="not JSON"
        missing=self.response(model);missing["choices"]=[]
        for body in (wrong,partial,malformed,missing):
            with httpx.Client(transport=httpx.MockTransport(lambda _:httpx.Response(200,json=body))) as client:
                with self.assertRaises(ReviewError):ChatReviewer("groq","mock",model,client).review(self.input)

    def test_rate_limit_no_key_leak(self):
        with httpx.Client(transport=httpx.MockTransport(lambda _:httpx.Response(429,headers={"Retry-After":"65"},json={"error":"mock-secret"}))) as client:
            with self.assertRaises(ReviewError) as e:
                ChatReviewer("groq","mock-secret","test/model",client).review(self.input)
        self.assertEqual(e.exception.status_code,429)
        self.assertEqual(e.exception.retry_after,65)
        self.assertNotIn("mock-secret",str(e.exception))

    def test_receipt_provider_isolation(self):
        model="test/model"
        with httpx.Client(transport=httpx.MockTransport(lambda _:httpx.Response(200,json=self.response(model)))) as client:
            record=ChatReviewer("groq","mock",model,client).review(self.input)
        spec={k:getattr(record,k) for k in ("model","benchmark_id","condition","baseline_commit","input_sha256")}
        self.assertTrue(same({**spec,"provider":"groq"},record))
        self.assertFalse(same({**spec,"provider":"gemini"},record))
        self.assertFalse(same({**spec,"provider":"openrouter"},record))

    def test_existing_gemini_job_keys_unchanged(self):
        with patch("backend.scorecard.orchestration.cli.build_input",return_value=self.input):
            legacy=make_specs(["SC-001"],["A"],1,"gemini-model","abc")[0]
            new=make_specs(["SC-001"],["A"],1,"gemini-model","abc","gemini")[0]
            self.assertEqual(legacy,new)
            self.assertEqual(legacy["provider"],"gemini")
            self.assertEqual(make_specs(["SC-001"],["A"],1,"test/model","abc","groq")[0]["provider"],"groq")
