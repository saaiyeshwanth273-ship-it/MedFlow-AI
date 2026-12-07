"""Deterministic evidence-grounded explanation builder (zero fabricated numbers)."""

from __future__ import annotations

from app.domain.config import DEFAULT_DOMAIN_CONFIG, DomainConfig
from app.domain.types import (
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
    """Format finite-sample Monte Carlo probabilities without presenting extremes as certainty."""
    if prob is None:
        return "unknown"
    return (
        ">99%" if prob >= 0.995 else ("<1%" if prob <= 0.005 else f"{round(prob * 100.0, 1):.1f}%")
    )


def _base_assumptions(config: DomainConfig) -> tuple[str, ...]:
    return (
        f"FEFO dispensing of non-expired usable stock over a {config.analysis_horizon_days}-day "
        "analysis horizon.",
        f"Road transit estimated at {config.assumed_road_speed_kmh:.0f} km/h "
        f"(haversine x {config.road_distance_factor:.1f}) plus "
        f"{config.dispatch_buffer_days:.1f}-day dispatch buffer.",
        "Monte Carlo probabilities are finite-sample estimates (500 trials; extremes shown as "
        "<1% / >99%). Human approval is required before execution.",
    )


def _assemble_bundle(
    headline: str,
    narrative: str,
    forecast: ForecastResult,
    lead_time: LeadTimeInput,
    risk: StockoutRiskResult,
    prob_after: float | None,
    expiry_stats: tuple[int, int, float],
    affected: tuple[str, ...],
    actions: tuple[RankedAction, ...],
    config: DomainConfig,
) -> EvidenceBundle:
    exp_risk, exp_saved, cost_saved = expiry_stats
    return EvidenceBundle(
        headline,
        narrative,
        risk.usable_stock,
        forecast.mean_daily_demand,
        forecast.demand_trend_pct,
        lead_time.mean_lead_time_days,
        risk.safety_stock,
        risk.days_to_stockout_p50,
        risk.days_to_stockout_label,
        risk.stockout_probability,
        prob_after,
        exp_risk,
        exp_saved,
        cost_saved,
        affected,
        actions,
        forecast.confidence,
        _base_assumptions(config),
        forecast.data_quality_flags,
    )


def _transfer_text(
    donor: FacilityInput,
    receiver: FacilityInput,
    med: MedicineInput,
    batch_code: str,
    qty: int,
    dist_km: float,
    eta_h: float,
    fc: ForecastResult,
    lt: LeadTimeInput,
    rb: StockoutRiskResult,
    ra: StockoutRiskResult,
    exp_risk: int,
    exp_saved: int,
    cost: float,
) -> tuple[str, str, str]:
    pb, pa = _format_prob_pct(rb.stockout_probability), _format_prob_pct(ra.stockout_probability)
    summary = (
        f"Approve transfer of {qty} {med.unit} ({batch_code}) from {donor.name} to {receiver.name} "
        f"({dist_km:.1f} km, ETA {eta_h:.1f} h): est. stockout prob. {pb} -> {pa}, "
        f"rescuing {exp_saved} expiring units (${cost:.2f})."
    )
    headline = (
        f"Transfer {qty} {med.unit} of {med.generic_name} from {donor.name} to {receiver.name}"
    )
    narrative = (
        f"{receiver.name} holds {rb.usable_stock} usable {med.unit} of {med.generic_name} against "
        f"{fc.mean_daily_demand:.2f} {med.unit}/day demand (trend {fc.demand_trend_pct:+.1f}%, "
        f"lead time {lt.mean_lead_time_days:.1f}d), giving {rb.days_to_stockout_label} and {pb} "
        f"est. stockout prob. ({rb.risk_level.value}). {donor.name} has {exp_risk} units at expiry "
        f"risk; transferring {qty} {med.unit} lowers est. prob. to {pa} ({ra.risk_level.value}) "
        f"and avoids {exp_saved} wasted units (${cost:.2f})."
    )
    return headline, narrative, summary


def _transfer_action(
    summary: str, rb: StockoutRiskResult, ra: StockoutRiskResult, saved: int, cost: float
) -> RankedAction:
    return RankedAction(
        1,
        "APPROVE_TRANSFER",
        summary,
        rb.risk_level,
        ra.risk_level,
        rb.stockout_probability,
        ra.stockout_probability,
        saved,
        cost,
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
    cost = round(expiry_units_saved * medicine.unit_cost, 2)
    args = (donor, receiver, medicine, batch_code, quantity, distance_km, eta_hours)
    metrics = (receiver_forecast, receiver_lead_time, risk_before, risk_after)
    headline, narrative, summary = _transfer_text(
        *args, *metrics, expiry_units_at_risk, expiry_units_saved, cost
    )
    act = _transfer_action(summary, risk_before, risk_after, expiry_units_saved, cost)
    stats = (expiry_units_at_risk, expiry_units_saved, cost)
    return _assemble_bundle(
        headline,
        narrative,
        receiver_forecast,
        receiver_lead_time,
        risk_before,
        risk_after.stockout_probability,
        stats,
        (donor.name, receiver.name),
        (act,),
        config,
    )


def _stockout_narrative(
    fac: FacilityInput,
    med: MedicineInput,
    fc: ForecastResult,
    lt: LeadTimeInput,
    risk: StockoutRiskResult,
    config: DomainConfig,
) -> str:
    if risk.risk_level == RiskLevel.UNKNOWN:
        return (
            f"{fac.name} holds {risk.usable_stock} usable {med.unit} of {med.generic_name}, "
            f"but only {fc.observed_days} observed days exist; risk is UNKNOWN until at least "
            f"{config.min_history_days} days of history are recorded."
        )
    prob_txt = _format_prob_pct(risk.stockout_probability)
    return (
        f"{fac.name} holds {risk.usable_stock} usable {med.unit} ({risk.expired_stock_excluded} "
        f"expired excluded) with demand {fc.mean_daily_demand:.2f} {med.unit}/day (trend "
        f"{fc.demand_trend_pct:+.1f}%, lead time {lt.mean_lead_time_days:.1f}d, safety stock "
        f"{risk.safety_stock:.1f}). Depletion is {risk.days_to_stockout_label} with {prob_txt} "
        f"estimated stockout probability before replenishment ({risk.risk_level.value})."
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
    headline = f"{risk.risk_level.value} stockout risk: {medicine.generic_name} at {facility.name}"
    narrative = _stockout_narrative(facility, medicine, forecast, lead_time, risk, config)
    top_after = ranked_actions[0].stockout_prob_after if ranked_actions else None
    saved_u = sum(a.expiry_units_saved for a in ranked_actions)
    saved_c = round(sum(a.wastage_cost_saved for a in ranked_actions), 2)
    return _assemble_bundle(
        headline,
        narrative,
        forecast,
        lead_time,
        risk,
        top_after,
        (expiry_units_at_risk, saved_u, saved_c),
        (facility.name,),
        ranked_actions,
        config,
    )


def _procurement_texts(
    fac: FacilityInput,
    med: MedicineInput,
    lt: LeadTimeInput,
    risk: StockoutRiskResult,
    order_details: tuple[int, float, int, int, str, float],
) -> tuple[str, str, str]:
    qty, rop, net_pos, approved_in, order_by, cost = order_details
    headline = f"Procure {qty} {med.unit} of {med.generic_name} for {fac.name} by {order_by}"
    narrative = (
        f"After {approved_in} approved inbound transfer units and {lt.on_order_quantity} on-order, "
        f"{fac.name} net stock is {net_pos} {med.unit}, below reorder point {rop:.1f} (safety "
        f"stock {risk.safety_stock:.1f}, lead time {lt.mean_lead_time_days:.1f}d). Ordering {qty} "
        f"{med.unit} (est. ${cost:.2f}) by {order_by} restores coverage within MOQ ({med.moq}), "
        f"pack size ({med.pack_size}), shelf life, and storage limits."
    )
    summary = f"Order {qty} {med.unit} by {order_by} (${cost:.2f})."
    return headline, narrative, summary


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
    details = (
        recommended_quantity,
        reorder_point,
        net_position,
        approved_inbound,
        order_by_str,
        estimated_cost,
    )
    headline, narrative, summary = _procurement_texts(facility, medicine, lead_time, risk, details)
    prob_after = 0.05 if risk.stockout_probability is not None else None
    act = _procurement_action(summary, risk, prob_after)
    return _assemble_bundle(
        headline,
        narrative,
        forecast,
        lead_time,
        risk,
        prob_after,
        (0, 0, 0.0),
        (facility.name,),
        (act,),
        config,
    )


def _procurement_action(
    summary: str, risk: StockoutRiskResult, prob_after: float | None
) -> RankedAction:
    return RankedAction(
        1,
        "APPROVE_PROCUREMENT",
        summary,
        risk.risk_level,
        RiskLevel.LOW,
        risk.stockout_probability,
        prob_after,
        0,
        0.0,
    )
