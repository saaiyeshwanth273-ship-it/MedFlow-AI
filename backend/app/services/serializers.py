"""Shared mappers from domain dataclasses to strict Pydantic schemas."""

from __future__ import annotations

import json
from dataclasses import asdict

from app.domain.pipeline import DashboardKpis, DecisionInsight
from app.domain.types import (
    BatchExpiryResult,
    EvidenceBundle,
    FacilityInput,
    ForecastResult,
    MedicineInput,
    ProcurementRecommendation,
    StockoutRiskResult,
)
from app.schemas.analytics import (
    DashboardKpisResponse,
    EvidenceResponse,
    ExpiryRiskResponse,
    InsightResponse,
    RankedActionResponse,
    StockoutRiskResponse,
)
from app.schemas.procurement import ProcurementRecommendationResponse
from app.services.proposal_serializers import (
    evidence_json_to_schema,
    serialize_procurement_proposals,
    serialize_transfer_proposals,
)

__all__ = [
    "evidence_json_to_schema",
    "evidence_to_schema",
    "expiry_to_schema",
    "insight_to_schema",
    "kpis_to_schema",
    "procurement_rec_to_schema",
    "serialize_evidence_json",
    "serialize_procurement_proposals",
    "serialize_transfer_proposals",
    "stockout_to_schema",
]


def serialize_evidence_json(evidence: EvidenceBundle) -> str:
    """Serialize an EvidenceBundle dataclass to canonical JSON for persistence."""
    return json.dumps(asdict(evidence), default=str)


def evidence_to_schema(ev: EvidenceBundle) -> EvidenceResponse:
    """Convert pure domain EvidenceBundle into strict EvidenceResponse schema."""
    return EvidenceResponse(
        headline=ev.headline,
        narrative=ev.narrative,
        usable_stock=ev.usable_stock,
        daily_demand_p50=ev.daily_demand_p50,
        demand_trend_pct=ev.demand_trend_pct,
        lead_time_mean_days=ev.lead_time_mean_days,
        safety_stock=ev.safety_stock,
        days_to_stockout_p50=ev.days_to_stockout_p50,
        days_to_stockout_label=ev.days_to_stockout_label,
        stockout_prob_before=ev.stockout_prob_before,
        stockout_prob_after=ev.stockout_prob_after,
        expiry_units_at_risk=ev.expiry_units_at_risk,
        expiry_units_saved=ev.expiry_units_saved,
        wastage_cost_saved=ev.wastage_cost_saved,
        affected_facilities=list(ev.affected_facilities),
        ranked_actions=[
            RankedActionResponse(
                rank=a.rank,
                action_type=a.action_type,
                summary=a.summary,
                risk_before=a.risk_before.value,
                risk_after=a.risk_after.value,
                stockout_prob_before=a.stockout_prob_before,
                stockout_prob_after=a.stockout_prob_after,
                expiry_units_saved=a.expiry_units_saved,
                wastage_cost_saved=a.wastage_cost_saved,
            )
            for a in ev.ranked_actions
        ],
        confidence=ev.confidence.value,
        assumptions=list(ev.assumptions),
        data_quality_warnings=list(ev.data_quality_warnings),
    )


def stockout_to_schema(
    risk: StockoutRiskResult,
    forecast: ForecastResult,
    fac: FacilityInput,
    med: MedicineInput,
) -> StockoutRiskResponse:
    """Map StockoutRiskResult + ForecastResult into StockoutRiskResponse."""
    return StockoutRiskResponse(
        facility_id=fac.id,
        facility_code=fac.code,
        facility_name=fac.name,
        medicine_id=med.id,
        medicine_code=med.code,
        medicine_name=med.generic_name,
        unit=med.unit,
        usable_stock=risk.usable_stock,
        expired_stock_excluded=risk.expired_stock_excluded,
        safety_stock=risk.safety_stock,
        daily_demand_p50=forecast.mean_daily_demand,
        demand_trend_pct=forecast.demand_trend_pct,
        days_to_stockout_p10=risk.days_to_stockout_p10,
        days_to_stockout_p50=risk.days_to_stockout_p50,
        days_to_stockout_p90=risk.days_to_stockout_p90,
        censored_p10=risk.censored_p10,
        censored_p50=risk.censored_p50,
        censored_p90=risk.censored_p90,
        horizon_days=risk.horizon_days,
        days_to_stockout_label=risk.days_to_stockout_label,
        stockout_probability=risk.stockout_probability,
        risk_level=risk.risk_level.value,
        forecast_method=risk.forecast_method.value,
        confidence=risk.confidence.value,
        data_quality_flags=list(risk.data_quality_flags),
    )


def expiry_to_schema(
    item: BatchExpiryResult, fac: FacilityInput, med: MedicineInput
) -> ExpiryRiskResponse:
    """Map BatchExpiryResult to ExpiryRiskResponse."""
    return ExpiryRiskResponse(
        batch_id=item.batch_id,
        batch_code=item.batch_code,
        facility_id=fac.id,
        facility_name=fac.name,
        medicine_id=med.id,
        medicine_name=med.generic_name,
        unit=med.unit,
        usable_quantity=item.usable_quantity,
        expiry_date=item.expiry_date,
        days_to_expiry=item.days_to_expiry,
        projected_consumed_before_expiry=item.projected_consumed_before_expiry,
        units_at_risk=item.units_at_risk,
        cost_at_risk=item.cost_at_risk,
        recommended_action=item.recommended_action.value,
    )


def insight_to_schema(item: DecisionInsight) -> InsightResponse:
    """Map DecisionInsight to InsightResponse."""
    return InsightResponse(
        facility_id=item.facility_id,
        medicine_id=item.medicine_id,
        facility_name=item.facility_name,
        medicine_name=item.medicine_name,
        risk_level=item.risk_level.value,
        priority_score=item.priority_score,
        evidence=evidence_to_schema(item.evidence),
    )


def kpis_to_schema(kpis: DashboardKpis) -> DashboardKpisResponse:
    """Map DashboardKpis to DashboardKpisResponse."""
    return DashboardKpisResponse(
        medicines_at_risk=kpis.medicines_at_risk,
        unknown_risk_items=kpis.unknown_risk_items,
        units_at_expiry_risk=kpis.units_at_expiry_risk,
        cost_at_expiry_risk=kpis.cost_at_expiry_risk,
        wastage_avoided_units=kpis.wastage_avoided_units,
        wastage_avoided_cost=kpis.wastage_avoided_cost,
        potential_wastage_avoided_units=kpis.potential_wastage_avoided_units,
        potential_wastage_avoided_cost=kpis.potential_wastage_avoided_cost,
        stockouts_prevented=kpis.stockouts_prevented,
        potential_stockouts_prevented=kpis.potential_stockouts_prevented,
        risk_counts=dict(kpis.risk_counts),
    )


def procurement_rec_to_schema(
    rec: ProcurementRecommendation, fac: FacilityInput, med: MedicineInput
) -> ProcurementRecommendationResponse:
    """Map ProcurementRecommendation to ProcurementRecommendationResponse."""
    return ProcurementRecommendationResponse(
        facility_id=fac.id,
        facility_name=fac.name,
        medicine_id=med.id,
        medicine_name=med.generic_name,
        unit=med.unit,
        recommended_quantity=rec.recommended_quantity,
        reorder_point=rec.reorder_point,
        target_stock_level=rec.target_stock_level,
        net_stock_position=rec.net_stock_position,
        approved_inbound_transfers=rec.approved_inbound_transfers,
        on_order_quantity=rec.on_order_quantity,
        order_by_date=rec.order_by_date,
        urgency=rec.urgency.value,
        estimated_cost=rec.estimated_cost,
        capped_by_shelf_life=rec.capped_by_shelf_life,
        capped_by_storage=rec.capped_by_storage,
        reason=rec.reason,
        evidence=evidence_to_schema(rec.evidence),
    )
