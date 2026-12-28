"""Explicit model adapters for Groq and OpenRouter; no automatic retries or tools."""
from decimal import Decimal, InvalidOperation
import re
import time
from uuid import uuid4
import httpx
from .contracts import ReviewPayload, ReviewResult
from .gemini import ReviewError

PROVIDERS = {
    "groq": ("https://api.groq.com/openai/v1", "Groq (custom code-review prompt)", "GROQ_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1", "OpenRouter (custom code-review prompt)", "OPENROUTER_API_KEY"),
}

def model_id(provider, model):
    if provider not in PROVIDERS or not re.fullmatch(r"[A-Za-z0-9._:/-]{1,160}",model):
        raise ValueError("Invalid provider/model ID")
    if provider == "openrouter" and not model.endswith(":free"):
        raise ValueError("Only explicitly named :free OpenRouter models are permitted")
    return model

def checked(response, provider):
    if response.status_code >= 400:
        retry = response.headers.get("Retry-After","")
        wait = int(retry) if retry.isdigit() and len(retry)<8 else None
        raise ReviewError(f"{provider} HTTP {response.status_code}: provider rejected request",
                          status_code=response.status_code,retry_after=wait)
    try:
        body=response.json()
    except ValueError as exc:
        raise ReviewError(f"{provider} returned invalid JSON") from exc
    if not isinstance(body,dict) or body.get("error"):
        raise ReviewError(f"{provider} returned an error response")
    return body

def zero_priced(row):
    try:
        pricing=row["pricing"]
        return all(Decimal(str(pricing[k]))==0 for k in ("prompt","completion")) and all(
            Decimal(str(v))==0 for v in pricing.values() if v is not None)
    except (KeyError,TypeError,ValueError,InvalidOperation):
        return False

def list_chat_models(provider,key,client=None):
    base,_,_=PROVIDERS[provider]
    own=client is None
    client=client or httpx.Client(timeout=30,follow_redirects=False)
    try:
        body=checked(client.get(base+"/models",headers={"Authorization":f"Bearer {key}"}),provider)
        rows=body.get("data",[])
        return sorted({r["id"] for r in rows if isinstance(r.get("id"),str)
            and (provider!="openrouter" or (r["id"].endswith(":free") and zero_priced(r)
            and "structured_outputs" in r.get("supported_parameters",[])))})
    except httpx.HTTPError as exc:
        raise ReviewError(f"{provider} model discovery network error") from exc
    finally:
        if own: client.close()

# The same response contract already supplied to Gemini via its provider-specific schema.
# JSON Schema avoids additional natural-language instructions in the shared prompt.
SCHEMA={
    "type":"object","additionalProperties":False,"required":["findings"],
    "properties":{"findings":{"type":"array","items":{
        "type":"object","additionalProperties":False,
        "required":["file","line","severity","description","suggested_fix"],
        "properties":{"file":{"type":"string"},"line":{"type":"integer"},
            "severity":{"type":"string","enum":["critical","high","medium","low","info"]},
            "description":{"type":"string"},"suggested_fix":{"type":"string"}}}}}
}

class ChatReviewer:
    def __init__(self,provider,key,model,client=None):
        if not key: raise ValueError("Missing API key")
        self.model=model_id(provider,model)
        self.provider=provider
        self.base,self.name,_=PROVIDERS[provider]
        self.key=key
        self.client=client

    def review(self,review_input):
        own=self.client is None
        client=self.client or httpx.Client(timeout=90,follow_redirects=False)
        payload={"model":self.model,"messages":[{"role":"user","content":review_input.prompt}],
                 "response_format":{"type":"json_schema","json_schema":{"name":"review","strict":True,"schema":SCHEMA}},
                 "stream":False}
        if self.provider=="groq":
            payload["max_completion_tokens"]=4096
        else:
            payload["max_tokens"]=4096
            payload["provider"]={"require_parameters":True,"allow_fallbacks":False,
                                 "max_price":{"prompt":0,"completion":0,"request":0}}
        try:
            start=time.perf_counter()
            body=checked(client.post(self.base+"/chat/completions",json=payload,
                          headers={"Authorization":f"Bearer {self.key}"}),self.provider)
            latency=round((time.perf_counter()-start)*1000,2)
        except httpx.HTTPError as exc:
            raise ReviewError(f"{self.provider} network error: {type(exc).__name__}; no automatic retry") from exc
        finally:
            if own: client.close()
        try:
            choice=body["choices"][0]
            message=choice["message"]
            if choice["finish_reason"]!="stop" or message.get("refusal") or message.get("tool_calls"):
                raise ValueError("Incomplete or refused")
            parsed=ReviewPayload.model_validate_json(message["content"])
            returned=body["model"]
            if not isinstance(returned,str) or not returned: raise ValueError("Missing model identity")
            # Free variant suffix may be absent in the returned model identifier.
            if returned.removesuffix(":free")!=self.model.removesuffix(":free"):
                raise ValueError("Unexpected model identity")
            route=body.get("provider") if self.provider=="openrouter" else None
            if self.provider=="openrouter" and not isinstance(route,str):
                raise ValueError("Missing routed provider identity")
            usage=body.get("usage") or {}
            cost=usage.get("cost") if self.provider=="openrouter" else None
            if self.provider=="openrouter" and cost is not None and Decimal(str(cost))!=0:
                raise ValueError("Unexpected nonzero cost")
            details=usage.get("completion_tokens_details") or {}
            # Returned ID and route are observable identities, not a guaranteed weight revision.
            identity=returned+(f" | route={route}" if route else "")
            return ReviewResult(run_id=uuid4().hex,benchmark_id=review_input.benchmark_id,
                baseline_commit=review_input.baseline_commit,condition=review_input.condition,
                input_sha256=review_input.input_sha256,reviewer=self.name,model=self.model,
                model_version=identity,source="live_api",latency_ms=latency,
                input_tokens=usage.get("prompt_tokens"),output_tokens=usage.get("completion_tokens"),
                thinking_tokens=details.get("reasoning_tokens"),total_tokens=usage.get("total_tokens"),
                cost_usd=cost,provider_response_id=body.get("id"),findings=parsed.findings)
        except (KeyError,IndexError,TypeError,ValueError,InvalidOperation,AttributeError) as exc:
            raise ReviewError(f"{self.provider} returned an invalid, incomplete or unexpected review; no result saved") from exc
