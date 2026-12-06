"""AI Decision Intelligence insights route."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_container, get_current_user, get_db
from app.db.models import User
from app.schemas.analytics import InsightResponse
from app.schemas.common import PaginatedResponse, ScenarioKey
from app.services.serializers import insight_to_schema

router = APIRouter(prefix="/insights", tags=["insights"])


@router.get("", response_model=PaginatedResponse[InsightResponse])
def list_insights(
    request: Request,
    scenario: ScenarioKey = Query(default="main"),
    risk_level: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"] | None = Query(
        default=None
    ),
    facility_id: int | None = Query(default=None, ge=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[InsightResponse]:
    """Return ranked explainable decision insights built strictly from computed evidence."""
    analysis = get_container(request).analytics.get_analysis(db, scenario)
    filtered = [
        insight_to_schema(i)
        for i in analysis.snapshot.insights
        if (risk_level is None or i.risk_level.value == risk_level)
        and (facility_id is None or i.facility_id == facility_id)
    ]
    start = (page - 1) * page_size
    return PaginatedResponse(
        items=filtered[start : start + page_size],
        total=len(filtered),
        page=page,
        page_size=page_size,
    )
