"""Pure typed data structures and enums for the MedFlow AI domain layer."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class RiskLevel(StrEnum):
    """Stockout risk severity tiers including UNKNOWN for insufficient history."""

    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    UNKNOWN = "UNKNOWN"


class ForecastMethod(StrEnum):
    """Demand forecasting model selected for a facility-medicine series."""

    HOLT_WINTERS_DAMPED = "HOLT_WINTERS_DAMPED"
    CROSTON_SBA = "CROSTON_SBA"
    EWMA = "EWMA"
    INSUFFICIENT_HISTORY = "INSUFFICIENT_HISTORY"


class ConfidenceLevel(StrEnum):
    """Evidence confidence derived from history length, missingness, and residual variance."""

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class ExpiryAction(StrEnum):
    """Recommended action for a stock batch under FEFO expiry analysis."""

    FLAG_FOR_DISPOSAL = "FLAG_FOR_DISPOSAL"
    REDISTRIBUTE = "REDISTRIBUTE"
    PRIORITISE_USE = "PRIORITISE_USE"
    REDUCE_NEXT_ORDER = "REDUCE_NEXT_ORDER"
    NO_ACTION = "NO_ACTION"


class Criticality(StrEnum):
    """Medicine clinical criticality tier driving service-level z-score."""

    VITAL = "VITAL"
    ESSENTIAL = "ESSENTIAL"
    NECESSARY = "NECESSARY"


class ProposalSource(StrEnum):
    """Distinguishes system-generated proposals from human-created requests."""

    OPTIMIZER = "OPTIMIZER"
    HUMAN = "HUMAN"


class ProposalStatus(StrEnum):
    """Human-in-the-loop proposal lifecycle states."""

    PROPOSED = "PROPOSED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    COMPLETED = "COMPLETED"
    EXPIRED = "EXPIRED"


@dataclass(frozen=True)
class FacilityInput:
    """Pure facility descriptor passed into domain calculations."""

    id: int
    code: str
    name: str
    facility_type: str
    latitude: float
    longitude: float
    storage_capacity_units: int
    has_cold_chain: bool
    vehicle_capacity_units: int


@dataclass(frozen=True)
class MedicineInput:
    """Pure medicine descriptor passed into domain calculations."""

    id: int
    code: str
    generic_name: str
    unit: str
    pack_size: int
    moq: int
    shelf_life_days: int
    requires_cold_chain: bool
    unit_cost: float
    criticality: Criticality


@dataclass(frozen=True)
class BatchInput:
    """Pure stock batch state passed into FEFO, expiry, and redistribution logic."""

    id: int
    batch_code: str
    facility_id: int
    medicine_id: int
    quantity_on_hand: int
    reserved_quantity: int
    expiry_date: date
    received_date: date

    @property
    def available_quantity(self) -> int:
        """Unreserved units physically on hand (before checking expiry date)."""
        return max(0, self.quantity_on_hand - self.reserved_quantity)


@dataclass(frozen=True)
class LeadTimeInput:
    """Supplier lead-time parameters and on-order pipeline for a facility-medicine pair."""

    facility_id: int
    medicine_id: int
    mean_lead_time_days: float
    std_lead_time_days: float
    on_order_quantity: int
    expected_delivery_date: date | None


@dataclass(frozen=True)
class ConsumptionPoint:
    """Single observed daily consumption record."""

    consumption_date: date
    quantity_consumed: float


@dataclass(frozen=True)
class ForecastResult:
    """Deterministic daily forecast and empirical bootstrap bands over the unified horizon."""

    facility_id: int
    medicine_id: int
    method: ForecastMethod
    horizon_days: int
    daily_p10: tuple[float, ...]
    daily_p50: tuple[float, ...]
    daily_p90: tuple[float, ...]
    mean_daily_demand: float
    daily_residual_std: float
    demand_trend_pct: float
    observed_days: int
    missing_days: int
    confidence: ConfidenceLevel
    data_quality_flags: tuple[str, ...]
    bootstrap_paths: tuple[tuple[float, ...], ...]


@dataclass(frozen=True)
class StockoutRiskResult:
    """FEFO usable-only depletion, Monte Carlo stockout probability, and right-censored DTS."""

    facility_id: int
    medicine_id: int
    usable_stock: int
    expired_stock_excluded: int
    safety_stock: float
    days_to_stockout_p10: float | None
    days_to_stockout_p50: float | None
    days_to_stockout_p90: float | None
    censored_p10: bool
    censored_p50: bool
    censored_p90: bool
    horizon_days: int
    days_to_stockout_label: str
    stockout_probability: float | None
    risk_level: RiskLevel
    forecast_method: ForecastMethod
    confidence: ConfidenceLevel
    data_quality_flags: tuple[str, ...]
    projected_usable_stock_p50: tuple[float, ...]


@dataclass(frozen=True)
class BatchExpiryResult:
    """Per-batch FEFO expiry projection and avoidable wastage estimate."""

    batch_id: int
    batch_code: str
    facility_id: int
    medicine_id: int
    usable_quantity: int
    expiry_date: date
    days_to_expiry: int
    projected_consumed_before_expiry: float
    units_at_risk: int
    cost_at_risk: float
    recommended_action: ExpiryAction


@dataclass(frozen=True)
class RankedAction:
    """Actionable recommendation with simulated before/after risk metrics."""

    rank: int
    action_type: str
    summary: str
    risk_before: RiskLevel
    risk_after: RiskLevel
    stockout_prob_before: float | None
    stockout_prob_after: float | None
    expiry_units_saved: int
    wastage_cost_saved: float


@dataclass(frozen=True)
class EvidenceBundle:
    """Structured evidence backing every generated alert, proposal, or narrative."""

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
    affected_facilities: tuple[str, ...]
    ranked_actions: tuple[RankedAction, ...]
    confidence: ConfidenceLevel
    assumptions: tuple[str, ...]
    data_quality_warnings: tuple[str, ...]


@dataclass(frozen=True)
class TransferCandidate:
    """Constrained redistribution proposal produced by the optimizer."""

    from_facility_id: int
    to_facility_id: int
    medicine_id: int
    batch_id: int
    quantity: int
    distance_km: float
    eta_hours: float
    remaining_shelf_life_on_arrival_days: int
    estimated_cost: float
    risk_before: RiskLevel
    risk_after: RiskLevel
    stockout_prob_before: float
    stockout_prob_after: float
    expiry_units_rescued: int
    expires_on_date: date
    composite_score: float
    evidence: EvidenceBundle


@dataclass(frozen=True)
class ProcurementRecommendation:
    """Post-redistribution procurement plan for a single facility-medicine pair."""

    facility_id: int
    medicine_id: int
    recommended_quantity: int
    reorder_point: float
    target_stock_level: float
    net_stock_position: int
    approved_inbound_transfers: int
    on_order_quantity: int
    order_by_date: date
    urgency: RiskLevel
    estimated_cost: float
    capped_by_shelf_life: bool
    capped_by_storage: bool
    reason: str
    evidence: EvidenceBundle
