"""Response schemas for dashboard KPIs, forecasting, expiry, insights, and demo scenario."""

from __future__ import annotations

from datetime import date

from app.schemas.common import StrictSchema


class FacilityResponse(StrictSchema):
    """Facility catalog item."""

    id: int
    code: str
    name: str
    facility_type: str
    latitude: float
    longitude: float
    storage_capacity_units: int
    has_cold_chain: bool
    vehicle_capacity_units: int


class MedicineResponse(StrictSchema):
    """Essential medicine catalog item."""

    id: int
    code: str
    generic_name: str
    unit: str
    pack_size: int
    moq: int
    shelf_life_days: int
    requires_cold_chain: bool
    unit_cost: float
    criticality: str


class RankedActionResponse(StrictSchema):
    """Single ranked action with before/after simulated risk."""

    rank: int
    action_type: str
    summary: str
    risk_before: str
    risk_after: str
    stockout_prob_before: float | None
    stockout_prob_after: float | None
    expiry_units_saved: int
    wastage_cost_saved: float


class EvidenceResponse(StrictSchema):
    """Structured evidence backing every recommendation and explanation."""

    headline: str
    narrative: str
    usable_stock: int
    daily_demand_p50: float
    demand_trend_pct: float
    lead_time_mean_days: float
    safety_stock: float
    days_to_stockout_p50: float | None
    days_to_stockout_label: str
    stockout_prob_before: float | None
    stockout_prob_after: float | None
    expiry_units_at_risk: int
    expiry_units_saved: int
    wastage_cost_saved: float
    affected_facilities: list[str]
    ranked_actions: list[RankedActionResponse]
    confidence: str
    assumptions: list[str]
    data_quality_warnings: list[str]


class StockoutRiskResponse(StrictSchema):
    """Stockout prediction row for one facility-medicine pair."""

    facility_id: int
    facility_code: str
    facility_name: str
    medicine_id: int
    medicine_code: str
    medicine_name: str
    unit: str
    usable_stock: int
    expired_stock_excluded: int
    safety_stock: float
    daily_demand_p50: float
    demand_trend_pct: float
    days_to_stockout_p10: float | None
    days_to_stockout_p50: float | None
    days_to_stockout_p90: float | None
    censored_p10: bool
    censored_p50: bool
    censored_p90: bool
    horizon_days: int
    days_to_stockout_label: str
    stockout_probability: float | None
    risk_level: str
    forecast_method: str
    confidence: str
    data_quality_flags: list[str]


class ProjectionPointResponse(StrictSchema):
    """Single day on the demand forecast and FEFO usable-stock projection chart."""

    date: date
    demand_p10: float
    demand_p50: float
    demand_p90: float
    projected_usable_stock: float


class HistoryPointResponse(StrictSchema):
    """Historical observed daily consumption point."""

    date: date
    quantity: float


class StockoutProjectionResponse(StrictSchema):
    """Detailed chart series + evidence for one facility-medicine pair."""

    as_of_date: date
    summary: StockoutRiskResponse
    history: list[HistoryPointResponse]
    projection: list[ProjectionPointResponse]
    evidence: EvidenceResponse


class ExpiryRiskResponse(StrictSchema):
    """Batch-level FEFO expiry intelligence row."""

    batch_id: int
    batch_code: str
    facility_id: int
    facility_name: str
    medicine_id: int
    medicine_name: str
    unit: str
    usable_quantity: int
    expiry_date: date
    days_to_expiry: int
    projected_consumed_before_expiry: float
    units_at_risk: int
    cost_at_risk: float
    recommended_action: str


class InsightResponse(StrictSchema):
    """Ranked explainable insight card."""

    facility_id: int
    medicine_id: int
    facility_name: str
    medicine_name: str
    risk_level: str
    priority_score: float
    evidence: EvidenceResponse


class DashboardKpisResponse(StrictSchema):
    """Unambiguous dashboard KPIs distinguishing realized vs proposed savings."""

    medicines_at_risk: int
    unknown_risk_items: int
    units_at_expiry_risk: int
    cost_at_expiry_risk: float
    wastage_avoided_units: int
    wastage_avoided_cost: float
    potential_wastage_avoided_units: int
    potential_wastage_avoided_cost: float
    stockouts_prevented: int
    potential_stockouts_prevented: int
    risk_counts: dict[str, int]


class DashboardResponse(StrictSchema):
    """Top-level dashboard payload."""

    scenario_key: str
    as_of_date: date
    kpis: DashboardKpisResponse
    top_risks: list[StockoutRiskResponse]
    top_insights: list[InsightResponse]
