"""Medicine expiry intelligence route."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_container, get_current_user, get_db
from app.db.models import User
from app.schemas.analytics import ExpiryRiskResponse
from app.schemas.common import PaginatedResponse, ScenarioKey
from app.services.serializers import expiry_to_schema

router = APIRouter(prefix="/expiry-risk", tags=["expiry"])


@router.get("", response_model=PaginatedResponse[ExpiryRiskResponse])
def list_expiry_risks(
    request: Request,
    scenario: ScenarioKey = Query(default="main"),
    facility_id: int | None = Query(default=None, ge=1),
    action: Literal[
        "FLAG_FOR_DISPOSAL", "REDISTRIBUTE", "PRIORITISE_USE", "REDUCE_NEXT_ORDER", "NO_ACTION"
    ]
    | None = Query(default=None),
    only_at_risk: bool = Query(default=False),
    max_days_to_expiry: int | None = Query(default=None, ge=-365, le=1000),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ExpiryRiskResponse]:
    """Return paginated FEFO batch expiry projections and avoidable wastage estimates."""
    analysis = get_container(request).analytics.get_analysis(db, scenario)
    loaded, snap = analysis.loaded, analysis.snapshot
    fac_map = {f.id: f for f in loaded.facilities}
    med_map = {m.id: m for m in loaded.medicines}

    filtered = []
    for item in snap.expiry_results:
        if facility_id is not None and item.facility_id != facility_id:
            continue
        if action is not None and item.recommended_action.value != action:
            continue
        if only_at_risk and item.units_at_risk <= 0:
            continue
        if max_days_to_expiry is not None and item.days_to_expiry > max_days_to_expiry:
            continue
        filtered.append(
            expiry_to_schema(item, fac_map[item.facility_id], med_map[item.medicine_id])
        )

    filtered.sort(key=lambda e: (-e.cost_at_risk, e.days_to_expiry, e.batch_id))
    start = (page - 1) * page_size
    return PaginatedResponse(
        items=filtered[start : start + page_size],
        total=len(filtered),
        page=page,
        page_size=page_size,
    )
