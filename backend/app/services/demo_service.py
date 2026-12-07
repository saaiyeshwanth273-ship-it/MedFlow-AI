"""Canonical A/B/C Demo Scenario service with live inspection and authorized reset."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import User
from app.domain.simulator import generate_demo_scenario
from app.repositories.proposal_repo import ProposalRepository, TransferListQuery
from app.schemas.analytics import StockoutRiskResponse
from app.schemas.audit import DemoScenarioResponse, DemoScenarioStockRow
from app.services.analytics_service import AnalyticsService, CachedAnalysis
from app.services.audit_service import record_audit_event
from app.services.serializers import (
    expiry_to_schema,
    insight_to_schema,
    kpis_to_schema,
    procurement_rec_to_schema,
    serialize_transfer_proposals,
    stockout_to_schema,
)


def _build_demo_matrix(
    analysis: CachedAnalysis,
) -> tuple[list[DemoScenarioStockRow], list[StockoutRiskResponse]]:
    loaded, snap = analysis.loaded, analysis.snapshot
    matrix: list[DemoScenarioStockRow] = []
    stockout_items: list[StockoutRiskResponse] = []
    for fac in sorted(loaded.facilities, key=lambda f: f.code):
        for med in sorted(loaded.medicines, key=lambda m: m.code):
            pair = (fac.id, med.id)
            if pair not in snap.stockout_risks:
                continue
            risk, fc = snap.stockout_risks[pair], snap.forecasts[pair]
            matrix.append(
                DemoScenarioStockRow(
                    facility_code=fac.code,
                    facility_name=fac.name,
                    medicine_code=med.code,
                    medicine_name=med.generic_name,
                    usable_stock=risk.usable_stock,
                    days_to_stockout_label=risk.days_to_stockout_label,
                    risk_level=risk.risk_level.value,
                )
            )
            stockout_items.append(stockout_to_schema(risk, fc, fac, med))
    return matrix, stockout_items


def get_demo_scenario_view(db: Session, analytics: AnalyticsService) -> DemoScenarioResponse:
    """Return full live analysis of the canonical A/B/C x X/Y/Z scenario."""
    analysis = analytics.get_analysis(db, "demo")
    loaded, snap = analysis.loaded, analysis.snapshot
    fac_map = {f.id: f for f in loaded.facilities}
    med_map = {m.id: m for m in loaded.medicines}
    matrix, stockout_items = _build_demo_matrix(analysis)
    expiry_items = [
        expiry_to_schema(e, fac_map[e.facility_id], med_map[e.medicine_id])
        for e in snap.expiry_results
    ]
    proposals, _ = ProposalRepository(db).list_transfers(
        TransferListQuery(scenario_key="demo", page=1, page_size=50)
    )
    proc_items = [
        procurement_rec_to_schema(p, fac_map[p.facility_id], med_map[p.medicine_id])
        for p in snap.procurement_recommendations
    ]
    return DemoScenarioResponse(
        as_of_date=loaded.as_of_date,
        kpis=kpis_to_schema(snap.kpis),
        stock_matrix=matrix,
        stockout_risks=stockout_items,
        expiry_risks=expiry_items,
        proposals=serialize_transfer_proposals(db, proposals),
        procurement_recommendations=proc_items,
        insights=[insight_to_schema(i) for i in snap.insights],
    )


def reset_demo_scenario(
    db: Session,
    *,
    actor: User,
    analytics: AnalyticsService,
    settings: Settings,
) -> DemoScenarioResponse:
    """Restore canonical A/B/C x X/Y/Z batches and clear demo proposals."""
    from app.repositories.seed_repo import persist_scenario

    demo_data = generate_demo_scenario(
        as_of_date=settings.simulation_as_of_date, seed=settings.seed_value
    )
    persist_scenario(db, demo_data)
    analytics.invalidate("demo")
    record_audit_event(
        db,
        actor=actor,
        action="DEMO_RESET",
        resource_type="scenario",
        resource_id="demo",
        outcome="SUCCESS",
        detail={"as_of_date": str(settings.simulation_as_of_date)},
    )
    db.commit()
    return get_demo_scenario_view(db, analytics)
