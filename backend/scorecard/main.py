"""Bootstrap API for the benchmark platform, not the ticket-booking target."""
from fastapi import FastAPI, Request
from starlette.middleware.trustedhost import TrustedHostMiddleware
from backend.scorecard.api.system import router
from backend.scorecard.api.dashboard import router as dashboard_router

app = FastAPI(
    title="AI Reviewer's Scorecard",
    version="0.16.0",
    description="Benchmark platform for independent AI code review evaluation.",
)
# Local research workbench. Reject non-loopback Host headers (DNS rebinding).
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost","127.0.0.1"])

@app.middleware("http")
async def local_response_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response

app.include_router(router, prefix="/api/v1")

app.include_router(dashboard_router, prefix="/api/v1")
