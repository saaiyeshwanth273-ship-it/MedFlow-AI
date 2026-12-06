"""Stockout risk table and daily demand/depletion projection chart routes."""

from __future__ import annotations

from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_container, get_current_user, get_db
from app.core.exceptions import NotFoundError
from app.db.models import User
from app.domain.explainer import build_stockout_evidence
from app.domain.types import RiskLevel
from app.schemas.analytics import (
    HistoryPointResponse,
    ProjectionPointResponse,
    StockoutProjectionResponse,
    StockoutRiskResponse,
)
from app.schemas.common import PaginatedResponse, ScenarioKey
from app.services.analytics_service import CachedAnalysis
from app.services.serializers import evidence_to_schema, stockout_to_schema

router = APIRouter(prefix="/stockout-risk", tags=["stockout"])

_RISK_RANK = {
    RiskLevel.CRITICAL: 0,
    RiskLevel.HIGH: 1,
    RiskLevel.UNKNOWN: 2,
    RiskLevel.MEDIUM: 3,
    RiskLevel.LOW: 4,
}


def _filter_stockout_rows(
    analysis: CachedAnalysis,
    facility_id: int | None,
    medicine_id: int | None,
    risk_level: str | None,
    search: str | None,
) -> list[StockoutRiskResponse]:
    loaded, snap = analysis.loaded, analysis.snapshot
    fac_map = {f.id: f for f in loaded.facilities}
    med_map = {m.id: m for m in loaded.medicines}
    q = search.strip().lower() if search else ""
    rows: list[StockoutRiskResponse] = []
    for (fid, mid), risk in snap.stockout_risks.items():
        if (facility_id is not None and fid != facility_id) or (
            medicine_id is not None and mid != medicine_id
        ):
            continue
        if risk_level is not None and risk.risk_level.value != risk_level:
            continue
        fac, med = fac_map[fid], med_map[mid]
        if (
            q
            and q not in fac.name.lower()
            and q not in med.generic_name.lower()
            and q not in med.code.lower()
        ):
            continue
        rows.append(stockout_to_schema(risk, snap.forecasts[(fid, mid)], fac, med))
    return rows


def _sort_stockout_rows(rows: list[StockoutRiskResponse], sort_by: str, sort_dir: str) -> None:
    reverse = sort_dir == "desc"
    if sort_by == "risk":
        rows.sort(
            key=lambda r: (_RISK_RANK[RiskLevel(r.risk_level)], r.days_to_stockout_p50 or 9999.0),
            reverse=reverse,
        )
    elif sort_by == "days_to_stockout":
        rows.sort(key=lambda r: r.days_to_stockout_p50 or 9999.0, reverse=reverse)
    elif sort_by == "probability":
        rows.sort(
            key=lambda r: r.stockout_probability if r.stockout_probability is not None else -1.0,
            reverse=not reverse,
        )
    else:
        rows.sort(key=lambda r: r.usable_stock, reverse=reverse)


@router.get("", response_model=PaginatedResponse[StockoutRiskResponse])
def list_stockout_risks(
    request: Request,
    scenario: ScenarioKey = Query(default="main"),
    facility_id: int | None = Query(default=None, ge=1),
    medicine_id: int | None = Query(default=None, ge=1),
    risk_level: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"] | None = Query(
        default=None
    ),
    search: str | None = Query(default=None, max_length=64),
    sort_by: Literal["risk", "days_to_stockout", "probability", "usable_stock"] = Query(
        default="risk"
    ),
    sort_dir: Literal["asc", "desc"] = Query(default="asc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[StockoutRiskResponse]:
    """Return paginated, filterable, sortable stockout predictions."""
    analysis = get_container(request).analytics.get_analysis(db, scenario)
    rows = _filter_stockout_rows(analysis, facility_id, medicine_id, risk_level, search)
    _sort_stockout_rows(rows, sort_by, sort_dir)
    start = (page - 1) * page_size
    return PaginatedResponse(
        items=rows[start : start + page_size], total=len(rows), page=page, page_size=page_size
    )


def _build_projection_series(
    analysis: CachedAnalysis, pair: tuple[int, int]
) -> tuple[list[HistoryPointResponse], list[ProjectionPointResponse]]:
    loaded, snap = analysis.loaded, analysis.snapshot
    fc, risk = snap.forecasts[pair], snap.stockout_risks[pair]
    history = [
        HistoryPointResponse(date=p.consumption_date, quantity=p.quantity_consumed)
        for p in loaded.consumption_by_pair.get(pair, [])[-60:]
    ]
    projection = [
        ProjectionPointResponse(
            date=loaded.as_of_date + timedelta(days=i + 1),
            demand_p10=fc.daily_p10[i],
            demand_p50=fc.daily_p50[i],
            demand_p90=fc.daily_p90[i],
            projected_usable_stock=risk.projected_usable_stock_p50[i],
        )
        for i in range(fc.horizon_days)
    ]
    return history, projection


def _resolve_pair_evidence(
    analysis: CachedAnalysis, facility_id: int, medicine_id: int
) -> StockoutProjectionResponse:
    loaded, snap = analysis.loaded, analysis.snapshot
    pair = (facility_id, medicine_id)
    fac = next(f for f in loaded.facilities if f.id == facility_id)
    med = next(m for m in loaded.medicines if m.id == medicine_id)
    fc, risk, lt = snap.forecasts[pair], snap.stockout_risks[pair], loaded.lead_times[pair]
    history, projection = _build_projection_series(analysis, pair)
    exp_u = sum(
        e.units_at_risk
        for e in snap.expiry_results
        if e.facility_id == facility_id and e.medicine_id == medicine_id and e.days_to_expiry > 0
    )
    match = next(
        (i for i in snap.insights if i.facility_id == facility_id and i.medicine_id == medicine_id),
        None,
    )
    evidence = (
        match.evidence
        if match is not None
        else build_stockout_evidence(
            facility=fac,
            medicine=med,
            forecast=fc,
            lead_time=lt,
            risk=risk,
            expiry_units_at_risk=exp_u,
            ranked_actions=(),
        )
    )
    return StockoutProjectionResponse(
        as_of_date=loaded.as_of_date,
        summary=stockout_to_schema(risk, fc, fac, med),
        history=history,
        projection=projection,
        evidence=evidence_to_schema(evidence),
    )


@router.get("/{facility_id}/{medicine_id}/projection", response_model=StockoutProjectionResponse)
def get_stockout_projection(
    facility_id: int,
    medicine_id: int,
    request: Request,
    scenario: ScenarioKey = Query(default="main"),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StockoutProjectionResponse:
    """Return historical demand + unified 60-day P10/P50/P90 forecast & FEFO projection."""
    analysis = get_container(request).analytics.get_analysis(db, scenario)
    if (facility_id, medicine_id) not in analysis.snapshot.stockout_risks:
        raise NotFoundError("Facility-medicine pair not found in this scenario.")
    return _resolve_pair_evidence(analysis, facility_id, medicine_id)
