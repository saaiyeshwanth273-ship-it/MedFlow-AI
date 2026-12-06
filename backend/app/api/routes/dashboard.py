"""Dashboard KPIs and reference catalog routes (facilities and medicines)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_container, get_current_user, get_db
from app.db.models import User
from app.domain.types import RiskLevel
from app.schemas.analytics import DashboardResponse, FacilityResponse, MedicineResponse
from app.schemas.common import PaginatedResponse, ScenarioKey
from app.services.serializers import insight_to_schema, kpis_to_schema, stockout_to_schema

router = APIRouter(tags=["dashboard"])

_RISK_ORDER = {
    RiskLevel.CRITICAL: 0,
    RiskLevel.HIGH: 1,
    RiskLevel.UNKNOWN: 2,
    RiskLevel.MEDIUM: 3,
    RiskLevel.LOW: 4,
}


@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(
    request: Request,
    scenario: ScenarioKey = Query(default="main"),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardResponse:
    """Return cached network KPIs, top urgent stockout risks, and top decision insights."""
    analytics = get_container(request).analytics
    analysis = analytics.get_analysis(db, scenario)
    loaded, snap = analysis.loaded, analysis.snapshot
    fac_map = {f.id: f for f in loaded.facilities}
    med_map = {m.id: m for m in loaded.medicines}

    ordered_risks = sorted(
        snap.stockout_risks.values(),
        key=lambda r: (
            _RISK_ORDER[r.risk_level],
            r.days_to_stockout_p50 if r.days_to_stockout_p50 is not None else 9999.0,
            -(r.stockout_probability or 0.0),
        ),
    )
    top_risks = [
        stockout_to_schema(
            r,
            snap.forecasts[(r.facility_id, r.medicine_id)],
            fac_map[r.facility_id],
            med_map[r.medicine_id],
        )
        for r in ordered_risks[:10]
    ]
    top_insights = [insight_to_schema(i) for i in snap.insights[:5]]
    return DashboardResponse(
        scenario_key=scenario,
        as_of_date=loaded.as_of_date,
        kpis=kpis_to_schema(snap.kpis),
        top_risks=top_risks,
        top_insights=top_insights,
    )


@router.get("/facilities", response_model=PaginatedResponse[FacilityResponse])
def list_facilities(
    request: Request,
    scenario: ScenarioKey = Query(default="main"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[FacilityResponse]:
    """Return paginated fictional facility list for a scenario."""
    analysis = get_container(request).analytics.get_analysis(db, scenario)
    facs = analysis.loaded.facilities
    start = (page - 1) * page_size
    chunk = facs[start : start + page_size]
    return PaginatedResponse(
        items=[
            FacilityResponse(
                id=f.id,
                code=f.code,
                name=f.name,
                facility_type=f.facility_type,
                latitude=f.latitude,
                longitude=f.longitude,
                storage_capacity_units=f.storage_capacity_units,
                has_cold_chain=f.has_cold_chain,
                vehicle_capacity_units=f.vehicle_capacity_units,
            )
            for f in chunk
        ],
        total=len(facs),
        page=page,
        page_size=page_size,
    )


@router.get("/medicines", response_model=PaginatedResponse[MedicineResponse])
def list_medicines(
    request: Request,
    scenario: ScenarioKey = Query(default="main"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[MedicineResponse]:
    """Return paginated essential generic medicine catalog for a scenario."""
    analysis = get_container(request).analytics.get_analysis(db, scenario)
    meds = analysis.loaded.medicines
    start = (page - 1) * page_size
    chunk = meds[start : start + page_size]
    return PaginatedResponse(
        items=[
            MedicineResponse(
                id=m.id,
                code=m.code,
                generic_name=m.generic_name,
                unit=m.unit,
                pack_size=m.pack_size,
                moq=m.moq,
                shelf_life_days=m.shelf_life_days,
                requires_cold_chain=m.requires_cold_chain,
                unit_cost=m.unit_cost,
                criticality=m.criticality.value,
            )
            for m in chunk
        ],
        total=len(meds),
        page=page,
        page_size=page_size,
    )
