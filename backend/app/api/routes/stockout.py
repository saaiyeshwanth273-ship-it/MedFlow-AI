"""Stockout risk table and daily demand/depletion projection chart routes."""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.query_params import AuthedRequestDeps, StockoutQueryParams
from app.core.exceptions import NotFoundError
from app.domain.explainer import StockoutEvidenceInput, build_stockout_evidence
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
    params: StockoutQueryParams,
) -> list[StockoutRiskResponse]:
    loaded, snap = analysis.loaded, analysis.snapshot
    fac_map = {f.id: f for f in loaded.facilities}
    med_map = {m.id: m for m in loaded.medicines}
    q = params.search.strip().lower() if params.search else ""
    rows: list[StockoutRiskResponse] = []
    for (fid, mid), risk in snap.stockout_risks.items():
        if (params.facility_id is not None and fid != params.facility_id) or (
            params.medicine_id is not None and mid != params.medicine_id
        ):
            continue
        if params.risk_level is not None and risk.risk_level.value != params.risk_level:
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
    params: Annotated[StockoutQueryParams, Depends()],
    ctx: Annotated[AuthedRequestDeps, Depends()],
) -> PaginatedResponse[StockoutRiskResponse]:
    """Return paginated, filterable, sortable stockout predictions."""
    analysis = ctx.container.analytics.get_analysis(ctx.db, params.scenario)
    rows = _filter_stockout_rows(analysis, params)
    _sort_stockout_rows(rows, params.sort_by, params.sort_dir)
    start = (params.page - 1) * params.page_size
    return PaginatedResponse(
        items=rows[start : start + params.page_size],
        total=len(rows),
        page=params.page,
        page_size=params.page_size,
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
            StockoutEvidenceInput(
                facility=fac,
                medicine=med,
                forecast=fc,
                lead_time=lt,
                risk=risk,
                expiry_units_at_risk=exp_u,
                ranked_actions=(),
            )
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
    ctx: Annotated[AuthedRequestDeps, Depends()],
    scenario: ScenarioKey = Query(default="main"),
) -> StockoutProjectionResponse:
    """Return historical demand + unified 60-day P10/P50/P90 forecast & FEFO projection."""
    analysis = ctx.container.analytics.get_analysis(ctx.db, scenario)
    if (facility_id, medicine_id) not in analysis.snapshot.stockout_risks:
        raise NotFoundError("Facility-medicine pair not found in this scenario.")
    return _resolve_pair_evidence(analysis, facility_id, medicine_id)
