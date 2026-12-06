"""Public health liveness probe route."""

from __future__ import annotations

from fastapi import APIRouter

from app.schemas.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    """Return minimal service liveness status without internal host details."""
    return HealthResponse(status="ok")
