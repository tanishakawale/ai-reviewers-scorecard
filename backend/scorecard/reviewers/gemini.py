"""Google Gemini Developer API, using an explicit custom code-review prompt."""
import json
import re
import time
from uuid import uuid4
import httpx
from .contracts import ReviewInput, ReviewPayload, ReviewResult

BASE="https://generativelanguage.googleapis.com/v1beta"
RESPONSE_SCHEMA={
    "type":"OBJECT","required":["findings"],"properties":{"findings":{"type":"ARRAY","items":{
        "type":"OBJECT","required":["file","line","severity","description","suggested_fix"],
        "properties":{"file":{"type":"STRING"},"line":{"type":"INTEGER"},
                      "severity":{"type":"STRING","enum":["critical","high","medium","low","info"]},
                      "description":{"type":"STRING"},"suggested_fix":{"type":"STRING"}}}}}
}

class ReviewError(RuntimeError):
    def __init__(self, message, status_code=None, retry_after=None):
        super().__init__(message)
        self.status_code=status_code
        self.retry_after=retry_after

def _checked(response):
    if response.status_code>=400:
        # Do not print raw response bodies, headers, credential values, or URLs with queries.
        hints={400:"request/model configuration rejected",401:"authentication failed",
               403:"key permissions or project access denied",404:"model unavailable",
               429:"quota or rate limit reached"}
        retry_after=response.headers.get("Retry-After","")
        seconds=int(retry_after) if retry_after.isdigit() and len(retry_after)<8 else None
        raise ReviewError(f"Gemini HTTP {response.status_code}: {hints.get(response.status_code,'provider error')}",
                          status_code=response.status_code,retry_after=seconds)
    try:
        return response.json()
    except ValueError as exc:
        raise ReviewError("Gemini returned invalid JSON") from exc

def _model_id(value):
    value=value.removeprefix("models/")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}",value):
        raise ValueError("Invalid Gemini model ID")
    return value

def list_models(key, client=None):
    own=client is None
    client=client or httpx.Client(timeout=30,follow_redirects=False)
    try:
        models=[]
        page=None
        for _ in range(10):
            params={"pageSize":100}
            if page: params["pageToken"]=page
            result=_checked(client.get(BASE+"/models",params=params,headers={"x-goog-api-key":key}))
            models.extend(m["name"].removeprefix("models/") for m in result.get("models",[])
                          if "generateContent" in m.get("supportedGenerationMethods",[]) and m.get("name","").startswith("models/gemini"))
            page=result.get("nextPageToken")
            if not page: return sorted(set(models))
        raise ReviewError("Model listing exceeded pagination safety limit")
    except httpx.HTTPError as exc:
        raise ReviewError("Gemini network request failed") from exc
    finally:
        if own: client.close()

class GeminiReviewer:
    def __init__(self,key,model,client=None):
        if not key: raise ValueError("Missing Gemini API key")
        self.key=key
        self.model=_model_id(model)
        self.client=client

    def review(self, review_input: ReviewInput) -> ReviewResult:
        own=self.client is None
        client=self.client or httpx.Client(timeout=90,follow_redirects=False)
        try:
            start=time.perf_counter()
            body=_checked(client.post(f"{BASE}/models/{self.model}:generateContent",
                headers={"x-goog-api-key":self.key},
                json={"contents":[{"role":"user","parts":[{"text":review_input.prompt}]}],
                      "generationConfig":{"responseMimeType":"application/json",
                                          "responseSchema":RESPONSE_SCHEMA,"maxOutputTokens":4096}}))
            latency=(time.perf_counter()-start)*1000
        except httpx.HTTPError as exc:
            raise ReviewError(f"Gemini network error: {type(exc).__name__}; no automatic retry") from exc
        finally:
            if own: client.close()
        candidates=body.get("candidates",[])
        if not candidates or candidates[0].get("finishReason")!="STOP":
            raise ReviewError("Gemini produced no complete review; do not count as a clean result")
        parts=candidates[0].get("content",{}).get("parts",[])
        raw="".join(p.get("text","") for p in parts if not p.get("thought",False))
        try:
            result=ReviewPayload.model_validate_json(raw)
        except ValueError as exc:
            raise ReviewError("Gemini returned a malformed review; no result saved") from exc
        usage=body.get("usageMetadata",{})
        return ReviewResult(run_id=uuid4().hex,benchmark_id=review_input.benchmark_id,
            baseline_commit=review_input.baseline_commit,condition=review_input.condition,
            input_sha256=review_input.input_sha256,reviewer="Gemini (custom code-review prompt)",
            model=self.model,model_version=body.get("modelVersion"),source="live_api",
            latency_ms=round(latency,2),input_tokens=usage.get("promptTokenCount"),
            output_tokens=usage.get("candidatesTokenCount"),thinking_tokens=usage.get("thoughtsTokenCount"),
            total_tokens=usage.get("totalTokenCount"),provider_response_id=body.get("responseId"),
            cost_usd=None,findings=result.findings)
