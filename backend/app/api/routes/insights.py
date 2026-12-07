"""AI Decision Intelligence insights route."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.query_params import AuthedRequestDeps, InsightsQueryParams
from app.schemas.analytics import InsightResponse
from app.schemas.common import PaginatedResponse
from app.services.serializers import insight_to_schema

router = APIRouter(prefix="/insights", tags=["insights"])


@router.get("", response_model=PaginatedResponse[InsightResponse])
def list_insights(
    params: Annotated[InsightsQueryParams, Depends()],
    ctx: Annotated[AuthedRequestDeps, Depends()],
) -> PaginatedResponse[InsightResponse]:
    """Return ranked explainable decision insights built strictly from computed evidence."""
    analysis = ctx.container.analytics.get_analysis(ctx.db, params.scenario)
    filtered = [
        insight_to_schema(i)
        for i in analysis.snapshot.insights
        if (params.risk_level is None or i.risk_level.value == params.risk_level)
        and (params.facility_id is None or i.facility_id == params.facility_id)
    ]
    start = (params.page - 1) * params.page_size
    return PaginatedResponse(
        items=filtered[start : start + params.page_size],
        total=len(filtered),
        page=params.page,
        page_size=params.page_size,
    )
