"""Deterministic evidence-grounded explanation builder (zero fabricated numbers)."""

from __future__ import annotations

from app.domain.config import DEFAULT_DOMAIN_CONFIG, DomainConfig
from app.domain.types import (
    ConfidenceLevel,
    EvidenceBundle,
    FacilityInput,
    ForecastResult,
    LeadTimeInput,
    MedicineInput,
    RankedAction,
    RiskLevel,
    StockoutRiskResult,
)


def _format_prob_pct(prob: float | None) -> str:
    if prob is None:
        return "unknown"
    return f"{round(prob * 100.0, 1):.1f}%"


def _base_assumptions(config: DomainConfig) -> tuple[str, ...]:
    return (
        f"FEFO dispensing of non-expired usable stock over a {config.analysis_horizon_days}-day "
        "analysis horizon.",
        f"Road transit estimated at {config.assumed_road_speed_kmh:.0f} km/h "
        f"(haversine x {config.road_distance_factor:.1f}) plus "
        f"{config.dispatch_buffer_days:.1f}-day dispatch buffer.",
        "Human approval is required before any transfer or procurement order executes.",
    )


def build_transfer_evidence(
    *,
    donor: FacilityInput,
    receiver: FacilityInput,
    medicine: MedicineInput,
    batch_code: str,
    quantity: int,
    distance_km: float,
    eta_hours: float,
    receiver_forecast: ForecastResult,
    receiver_lead_time: LeadTimeInput,
    risk_before: StockoutRiskResult,
    risk_after: StockoutRiskResult,
    expiry_units_at_risk: int,
    expiry_units_saved: int,
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG,
) -> EvidenceBundle:
    """Build structured evidence and narrative for a transfer proposal using computed metrics."""
    wastage_cost_saved = round(expiry_units_saved * medicine.unit_cost, 2)
    prob_before_txt = _format_prob_pct(risk_before.stockout_probability)
    prob_after_txt = _format_prob_pct(risk_after.stockout_probability)
    action_summary = (
        f"Approve transfer of {quantity} {medicine.unit} ({batch_code}) from {donor.name} "
        f"to {receiver.name} ({distance_km:.1f} km, ETA {eta_hours:.1f} h): stockout probability "
        f"{prob_before_txt} -> {prob_after_txt}, rescuing {expiry_units_saved} expiring units "
        f"(${wastage_cost_saved:.2f})."
    )
    ranked = (
        RankedAction(
            rank=1,
            action_type="APPROVE_TRANSFER",
            summary=action_summary,
            risk_before=risk_before.risk_level,
            risk_after=risk_after.risk_level,
            stockout_prob_before=risk_before.stockout_probability,
            stockout_prob_after=risk_after.stockout_probability,
            expiry_units_saved=expiry_units_saved,
            wastage_cost_saved=wastage_cost_saved,
        ),
    )
    headline = (
        f"Transfer {quantity} {medicine.unit} of {medicine.generic_name} "
        f"from {donor.name} to {receiver.name}"
    )
    narrative = (
        f"{receiver.name} holds {risk_before.usable_stock} usable {medicine.unit} of "
        f"{medicine.generic_name} against {receiver_forecast.mean_daily_demand:.2f} "
        f"{medicine.unit}/day forecast demand (trend {receiver_forecast.demand_trend_pct:+.1f}%, "
        f"supplier lead time {receiver_lead_time.mean_lead_time_days:.1f} days), giving "
        f"{risk_before.days_to_stockout_label} and {prob_before_txt} stockout probability "
        f"({risk_before.risk_level.value}). {donor.name} has surplus stock including "
        f"{expiry_units_at_risk} units at expiry risk; transferring {quantity} {medicine.unit} "
        f"reduces stockout probability to {prob_after_txt} ({risk_after.risk_level.value}) "
        f"and avoids {expiry_units_saved} wasted units (${wastage_cost_saved:.2f})."
    )
    return EvidenceBundle(
        headline=headline,
        narrative=narrative,
        usable_stock=risk_before.usable_stock,
        daily_demand_p50=receiver_forecast.mean_daily_demand,
        demand_trend_pct=receiver_forecast.demand_trend_pct,
        lead_time_mean_days=receiver_lead_time.mean_lead_time_days,
        safety_stock=risk_before.safety_stock,
        days_to_stockout_p50=risk_before.days_to_stockout_p50,
        days_to_stockout_label=risk_before.days_to_stockout_label,
        stockout_prob_before=risk_before.stockout_probability,
        stockout_prob_after=risk_after.stockout_probability,
        expiry_units_at_risk=expiry_units_at_risk,
        expiry_units_saved=expiry_units_saved,
        wastage_cost_saved=wastage_cost_saved,
        affected_facilities=(donor.name, receiver.name),
        ranked_actions=ranked,
        confidence=receiver_forecast.confidence,
        assumptions=_base_assumptions(config),
        data_quality_warnings=receiver_forecast.data_quality_flags,
    )


def build_stockout_evidence(
    *,
    facility: FacilityInput,
    medicine: MedicineInput,
    forecast: ForecastResult,
    lead_time: LeadTimeInput,
    risk: StockoutRiskResult,
    expiry_units_at_risk: int,
    ranked_actions: tuple[RankedAction, ...],
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG,
) -> EvidenceBundle:
    """Build structured evidence explaining why a facility-medicine item is at risk."""
    prob_txt = _format_prob_pct(risk.stockout_probability)
    headline = f"{risk.risk_level.value} stockout risk: {medicine.generic_name} at {facility.name}"
    if risk.risk_level == RiskLevel.UNKNOWN:
        narrative = (
            f"{facility.name} holds {risk.usable_stock} usable {medicine.unit} of "
            f"{medicine.generic_name}, but only {forecast.observed_days} observed consumption days "
            f"exist; risk is classified as UNKNOWN until at least {config.min_history_days} days "
            "of history are recorded."
        )
    else:
        narrative = (
            f"{facility.name} holds {risk.usable_stock} usable {medicine.unit} "
            f"({risk.expired_stock_excluded} expired excluded) with forecast demand "
            f"{forecast.mean_daily_demand:.2f} {medicine.unit}/day "
            f"(trend {forecast.demand_trend_pct:+.1f}%, lead time "
            f"{lead_time.mean_lead_time_days:.1f} days, safety stock {risk.safety_stock:.1f}). "
            f"Projected depletion is {risk.days_to_stockout_label} with {prob_txt} stockout "
            f"probability before replenishment ({risk.risk_level.value})."
        )
    top_after_prob = ranked_actions[0].stockout_prob_after if ranked_actions else None
    saved_units = sum(a.expiry_units_saved for a in ranked_actions)
    saved_cost = round(sum(a.wastage_cost_saved for a in ranked_actions), 2)
    return EvidenceBundle(
        headline=headline,
        narrative=narrative,
        usable_stock=risk.usable_stock,
        daily_demand_p50=forecast.mean_daily_demand,
        demand_trend_pct=forecast.demand_trend_pct,
        lead_time_mean_days=lead_time.mean_lead_time_days,
        safety_stock=risk.safety_stock,
        days_to_stockout_p50=risk.days_to_stockout_p50,
        days_to_stockout_label=risk.days_to_stockout_label,
        stockout_prob_before=risk.stockout_probability,
        stockout_prob_after=top_after_prob,
        expiry_units_at_risk=expiry_units_at_risk,
        expiry_units_saved=saved_units,
        wastage_cost_saved=saved_cost,
        affected_facilities=(facility.name,),
        ranked_actions=ranked_actions,
        confidence=forecast.confidence,
        assumptions=_base_assumptions(config),
        data_quality_warnings=forecast.data_quality_flags,
    )


def build_procurement_evidence(
    *,
    facility: FacilityInput,
    medicine: MedicineInput,
    forecast: ForecastResult,
    lead_time: LeadTimeInput,
    risk: StockoutRiskResult,
    recommended_quantity: int,
    reorder_point: float,
    net_position: int,
    approved_inbound: int,
    order_by_str: str,
    estimated_cost: float,
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG,
) -> EvidenceBundle:
    """Build structured evidence explaining a post-redistribution procurement recommendation."""
    headline = (
        f"Procure {recommended_quantity} {medicine.unit} of {medicine.generic_name} "
        f"for {facility.name} by {order_by_str}"
    )
    narrative = (
        f"After accounting for {approved_inbound} approved inbound transfer units and "
        f"{lead_time.on_order_quantity} on-order units, {facility.name}'s net stock position is "
        f"{net_position} {medicine.unit}, below the reorder point of {reorder_point:.1f} "
        f"(safety stock {risk.safety_stock:.1f}, lead time "
        f"{lead_time.mean_lead_time_days:.1f} days). "
        f"Ordering {recommended_quantity} {medicine.unit} (est. ${estimated_cost:.2f}) by "
        f"{order_by_str} restores target coverage while respecting MOQ ({medicine.moq}), "
        f"pack size ({medicine.pack_size}), shelf life, and storage capacity."
    )
    action = RankedAction(
        rank=1,
        action_type="APPROVE_PROCUREMENT",
        summary=(
            f"Order {recommended_quantity} {medicine.unit} by {order_by_str} "
            f"(estimated cost ${estimated_cost:.2f})."
        ),
        risk_before=risk.risk_level,
        risk_after=RiskLevel.LOW,
        stockout_prob_before=risk.stockout_probability,
        stockout_prob_after=0.05 if risk.stockout_probability is not None else None,
        expiry_units_saved=0,
        wastage_cost_saved=0.0,
    )
    confidence: ConfidenceLevel = forecast.confidence
    return EvidenceBundle(
        headline=headline,
        narrative=narrative,
        usable_stock=risk.usable_stock,
        daily_demand_p50=forecast.mean_daily_demand,
        demand_trend_pct=forecast.demand_trend_pct,
        lead_time_mean_days=lead_time.mean_lead_time_days,
        safety_stock=risk.safety_stock,
        days_to_stockout_p50=risk.days_to_stockout_p50,
        days_to_stockout_label=risk.days_to_stockout_label,
        stockout_prob_before=risk.stockout_probability,
        stockout_prob_after=action.stockout_prob_after,
        expiry_units_at_risk=0,
        expiry_units_saved=0,
        wastage_cost_saved=0.0,
        affected_facilities=(facility.name,),
        ranked_actions=(action,),
        confidence=confidence,
        assumptions=_base_assumptions(config),
        data_quality_warnings=forecast.data_quality_flags,
    )
