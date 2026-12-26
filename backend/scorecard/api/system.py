from fastapi import APIRouter
from pydantic import BaseModel
from typing import Literal

router = APIRouter(tags=["system"])

class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: Literal["scorecard"]

@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Liveness only: no database or reviewer connectivity is implied."""
    return HealthResponse(status="ok", service="scorecard")
