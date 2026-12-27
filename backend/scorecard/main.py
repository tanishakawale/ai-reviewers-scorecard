"""Bootstrap API for the benchmark platform, not the ticket-booking target."""
from fastapi import FastAPI
from backend.scorecard.api.system import router
from backend.scorecard.api.dashboard import router as dashboard_router

app = FastAPI(
    title="AI Reviewer's Scorecard",
    version="0.10.0",
    description="Benchmark platform for independent AI code review evaluation.",
)
app.include_router(router, prefix="/api/v1")

app.include_router(dashboard_router, prefix="/api/v1")
