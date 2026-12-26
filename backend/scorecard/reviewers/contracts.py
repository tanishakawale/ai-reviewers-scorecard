"""Provider-neutral, validated review record."""
from typing import Literal, Protocol
from pydantic import BaseModel, ConfigDict, Field

Condition = Literal["A","B","C"]
Severity = Literal["critical","high","medium","low","info"]

class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    file: str = Field(min_length=1,max_length=250)
    line: int = Field(ge=1,strict=True)
    severity: Severity
    description: str = Field(min_length=1,max_length=4000)
    suggested_fix: str = Field(min_length=1,max_length=4000)

class ReviewPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    findings: list[Finding] = Field(max_length=50)

class ReviewInput(BaseModel):
    benchmark_id: str
    baseline_commit: str
    condition: Condition
    prompt: str
    input_sha256: str

class ReviewResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str
    benchmark_id: str
    baseline_commit: str
    condition: Condition
    input_sha256: str
    reviewer: str
    model: str
    model_version: str | None = None
    source: Literal["live_api","manual_import","simulated_fixture"]
    latency_ms: float | None = Field(default=None,ge=0)
    input_tokens: int | None = Field(default=None,ge=0)
    output_tokens: int | None = Field(default=None,ge=0)
    thinking_tokens: int | None = Field(default=None,ge=0)
    total_tokens: int | None = Field(default=None,ge=0)
    cost_usd: float | None = Field(default=None,ge=0)
    provider_response_id: str | None = None
    findings: list[Finding]

class Reviewer(Protocol):
    def review(self, review_input: ReviewInput) -> ReviewResult: ...
