"""Medicine expiry intelligence route."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.query_params import AuthedRequestDeps, ExpiryQueryParams
from app.schemas.analytics import ExpiryRiskResponse
from app.schemas.common import PaginatedResponse
from app.services.analytics_service import CachedAnalysis
from app.services.serializers import expiry_to_schema

router = APIRouter(prefix="/expiry-risk", tags=["expiry"])


def _filter_expiry_rows(
    analysis: CachedAnalysis,
    params: ExpiryQueryParams,
) -> list[ExpiryRiskResponse]:
    loaded, snap = analysis.loaded, analysis.snapshot
    fac_map = {f.id: f for f in loaded.facilities}
    med_map = {m.id: m for m in loaded.medicines}
    filtered: list[ExpiryRiskResponse] = []
    for item in snap.expiry_results:
        if (
            (params.facility_id is not None and item.facility_id != params.facility_id)
            or (params.action is not None and item.recommended_action.value != params.action)
            or (params.only_at_risk and item.units_at_risk <= 0)
            or (
                params.max_days_to_expiry is not None
                and item.days_to_expiry > params.max_days_to_expiry
            )
        ):
            continue
        filtered.append(
            expiry_to_schema(item, fac_map[item.facility_id], med_map[item.medicine_id])
        )
    filtered.sort(key=lambda e: (-e.cost_at_risk, e.days_to_expiry, e.batch_id))
    return filtered


@router.get("", response_model=PaginatedResponse[ExpiryRiskResponse])
def list_expiry_risks(
    params: Annotated[ExpiryQueryParams, Depends()],
    ctx: Annotated[AuthedRequestDeps, Depends()],
) -> PaginatedResponse[ExpiryRiskResponse]:
    """Return paginated FEFO batch expiry projections and avoidable wastage estimates."""
    analysis = ctx.container.analytics.get_analysis(ctx.db, params.scenario)
    filtered = _filter_expiry_rows(analysis, params)
    start = (params.page - 1) * params.page_size
    return PaginatedResponse(
        items=filtered[start : start + params.page_size],
        total=len(filtered),
        page=params.page,
        page_size=params.page_size,
    )
