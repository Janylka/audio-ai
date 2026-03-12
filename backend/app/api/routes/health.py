"""
Health-check endpoint.

GET /api/v1/health → {"status": "ok", "version": "1.0.0"}

Used by Docker / k8s readiness probes and the frontend to detect
whether the backend is running before showing the UI.
"""
from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["Health"])


class HealthResponse(BaseModel):
    status: str
    version: str


@router.get("/health", response_model=HealthResponse, summary="Health check")
async def health_check() -> HealthResponse:
    return HealthResponse(status="ok", version="1.0.0")
