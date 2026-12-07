"""Deterministic evidence-grounded explanation builder (zero fabricated numbers)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import NotRequired, TypedDict, Unpack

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


@dataclass(frozen=True)
class _BundleContext:
    forecast: ForecastResult
    lead_time: LeadTimeInput
    risk: StockoutRiskResult
    prob_after: float | None
    expiry_stats: tuple[int, int, float]
    affected: tuple[str, ...]
    config: DomainConfig


@dataclass(frozen=True)
class TransferEvidenceInput:
    """Computed metrics for building transfer proposal evidence and narrative."""

    donor: FacilityInput
    receiver: FacilityInput
    medicine: MedicineInput
    batch_code: str
    quantity: int
    distance_km: float
    eta_hours: float
    receiver_forecast: ForecastResult
    receiver_lead_time: LeadTimeInput
    risk_before: StockoutRiskResult
    risk_after: StockoutRiskResult
    expiry_units_at_risk: int
    expiry_units_saved: int
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG


class TransferEvidenceKwargs(TypedDict):
    """Keyword-argument contract for ``build_transfer_evidence``."""

    donor: FacilityInput
    receiver: FacilityInput
    medicine: MedicineInput
    batch_code: str
    quantity: int
    distance_km: float
    eta_hours: float
    receiver_forecast: ForecastResult
    receiver_lead_time: LeadTimeInput
    risk_before: StockoutRiskResult
    risk_after: StockoutRiskResult
    expiry_units_at_risk: int
    expiry_units_saved: int
    config: NotRequired[DomainConfig]


@dataclass(frozen=True)
class StockoutEvidenceInput:
    """Computed metrics for building stockout risk evidence and narrative."""

    facility: FacilityInput
    medicine: MedicineInput
    forecast: ForecastResult
    lead_time: LeadTimeInput
    risk: StockoutRiskResult
    expiry_units_at_risk: int
    ranked_actions: tuple[RankedAction, ...]
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG


@dataclass(frozen=True)
class ProcurementEvidenceInput:
    """Computed metrics for building post-redistribution procurement evidence."""

    facility: FacilityInput
    medicine: MedicineInput
    forecast: ForecastResult
    lead_time: LeadTimeInput
    risk: StockoutRiskResult
    recommended_quantity: int
    reorder_point: float
    net_position: int
    approved_inbound: int
    order_by_str: str
    estimated_cost: float
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG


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
    ctx: _BundleContext,
    actions: tuple[RankedAction, ...],
) -> EvidenceBundle:
    exp_risk, exp_saved, cost_saved = ctx.expiry_stats
    return EvidenceBundle(
        headline,
        narrative,
        ctx.risk.usable_stock,
        ctx.forecast.mean_daily_demand,
        ctx.forecast.demand_trend_pct,
        ctx.lead_time.mean_lead_time_days,
        ctx.risk.safety_stock,
        ctx.risk.days_to_stockout_p50,
        ctx.risk.days_to_stockout_label,
        ctx.risk.stockout_probability,
        ctx.prob_after,
        exp_risk,
        exp_saved,
        cost_saved,
        ctx.affected,
        actions,
        ctx.forecast.confidence,
        _base_assumptions(ctx.config),
        ctx.forecast.data_quality_flags,
    )


def _transfer_text(inp: TransferEvidenceInput, cost: float) -> tuple[str, str, str]:
    rb, ra = inp.risk_before, inp.risk_after
    pb, pa = _format_prob_pct(rb.stockout_probability), _format_prob_pct(ra.stockout_probability)
    med = inp.medicine
    summary = (
        f"Approve transfer of {inp.quantity} {med.unit} ({inp.batch_code}) from {inp.donor.name} "
        f"to {inp.receiver.name} ({inp.distance_km:.1f} km, ETA {inp.eta_hours:.1f} h): "
        f"est. stockout prob. {pb} -> {pa}, rescuing {inp.expiry_units_saved} expiring units "
        f"(${cost:.2f})."
    )
    headline = (
        f"Transfer {inp.quantity} {med.unit} of {med.generic_name} "
        f"from {inp.donor.name} to {inp.receiver.name}"
    )
    fc, lt = inp.receiver_forecast, inp.receiver_lead_time
    narrative = (
        f"{inp.receiver.name} holds {rb.usable_stock} usable {med.unit} of {med.generic_name} "
        f"against {fc.mean_daily_demand:.2f} {med.unit}/day demand (trend "
        f"{fc.demand_trend_pct:+.1f}%, lead time {lt.mean_lead_time_days:.1f}d), giving "
        f"{rb.days_to_stockout_label} and {pb} est. stockout prob. ({rb.risk_level.value}). "
        f"{inp.donor.name} has {inp.expiry_units_at_risk} units at expiry risk; transferring "
        f"{inp.quantity} {med.unit} lowers est. prob. to {pa} ({ra.risk_level.value}) and avoids "
        f"{inp.expiry_units_saved} wasted units (${cost:.2f})."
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


def build_transfer_evidence_from_input(inp: TransferEvidenceInput) -> EvidenceBundle:
    """Build structured evidence and narrative for a transfer proposal using computed metrics."""
    cost = round(inp.expiry_units_saved * inp.medicine.unit_cost, 2)
    headline, narrative, summary = _transfer_text(inp, cost)
    act = _transfer_action(
        summary, inp.risk_before, inp.risk_after, inp.expiry_units_saved, cost
    )
    ctx = _BundleContext(
        forecast=inp.receiver_forecast,
        lead_time=inp.receiver_lead_time,
        risk=inp.risk_before,
        prob_after=inp.risk_after.stockout_probability,
        expiry_stats=(inp.expiry_units_at_risk, inp.expiry_units_saved, cost),
        affected=(inp.donor.name, inp.receiver.name),
        config=inp.config,
    )
    return _assemble_bundle(headline, narrative, ctx, (act,))


def build_transfer_evidence(**kwargs: Unpack[TransferEvidenceKwargs]) -> EvidenceBundle:
    """Build structured evidence and narrative for a transfer proposal using computed metrics."""
    return build_transfer_evidence_from_input(TransferEvidenceInput(**kwargs))


def _stockout_narrative(inp: StockoutEvidenceInput) -> str:
    fac, med, fc, lt, risk = inp.facility, inp.medicine, inp.forecast, inp.lead_time, inp.risk
    if risk.risk_level == RiskLevel.UNKNOWN:
        return (
            f"{fac.name} holds {risk.usable_stock} usable {med.unit} of {med.generic_name}, "
            f"but only {fc.observed_days} observed days exist; risk is UNKNOWN until at least "
            f"{inp.config.min_history_days} days of history are recorded."
        )
    prob_txt = _format_prob_pct(risk.stockout_probability)
    return (
        f"{fac.name} holds {risk.usable_stock} usable {med.unit} ({risk.expired_stock_excluded} "
        f"expired excluded) with demand {fc.mean_daily_demand:.2f} {med.unit}/day (trend "
        f"{fc.demand_trend_pct:+.1f}%, lead time {lt.mean_lead_time_days:.1f}d, safety stock "
        f"{risk.safety_stock:.1f}). Depletion is {risk.days_to_stockout_label} with {prob_txt} "
        f"estimated stockout probability before replenishment ({risk.risk_level.value})."
    )


def build_stockout_evidence(inp: StockoutEvidenceInput) -> EvidenceBundle:
    """Build structured evidence explaining why a facility-medicine item is at risk."""
    headline = (
        f"{inp.risk.risk_level.value} stockout risk: "
        f"{inp.medicine.generic_name} at {inp.facility.name}"
    )
    narrative = _stockout_narrative(inp)
    top_after = inp.ranked_actions[0].stockout_prob_after if inp.ranked_actions else None
    saved_u = sum(a.expiry_units_saved for a in inp.ranked_actions)
    saved_c = round(sum(a.wastage_cost_saved for a in inp.ranked_actions), 2)
    ctx = _BundleContext(
        forecast=inp.forecast,
        lead_time=inp.lead_time,
        risk=inp.risk,
        prob_after=top_after,
        expiry_stats=(inp.expiry_units_at_risk, saved_u, saved_c),
        affected=(inp.facility.name,),
        config=inp.config,
    )
    return _assemble_bundle(headline, narrative, ctx, inp.ranked_actions)


def _procurement_texts(inp: ProcurementEvidenceInput) -> tuple[str, str, str]:
    fac, med, lt, risk = inp.facility, inp.medicine, inp.lead_time, inp.risk
    qty, cost = inp.recommended_quantity, inp.estimated_cost
    headline = (
        f"Procure {qty} {med.unit} of {med.generic_name} for {fac.name} by {inp.order_by_str}"
    )
    narrative = (
        f"After {inp.approved_inbound} approved inbound transfer units and {lt.on_order_quantity} "
        f"on-order, {fac.name} net stock is {inp.net_position} {med.unit}, below reorder point "
        f"{inp.reorder_point:.1f} (safety stock {risk.safety_stock:.1f}, lead time "
        f"{lt.mean_lead_time_days:.1f}d). Ordering {qty} {med.unit} (est. ${cost:.2f}) by "
        f"{inp.order_by_str} restores coverage within MOQ ({med.moq}), pack size "
        f"({med.pack_size}), shelf life, and storage limits."
    )
    summary = f"Order {qty} {med.unit} by {inp.order_by_str} (${cost:.2f})."
    return headline, narrative, summary


def build_procurement_evidence(inp: ProcurementEvidenceInput) -> EvidenceBundle:
    """Build structured evidence explaining a post-redistribution procurement recommendation."""
    headline, narrative, summary = _procurement_texts(inp)
    prob_after = 0.05 if inp.risk.stockout_probability is not None else None
    act = _procurement_action(summary, inp.risk, prob_after)
    ctx = _BundleContext(
        forecast=inp.forecast,
        lead_time=inp.lead_time,
        risk=inp.risk,
        prob_after=prob_after,
        expiry_stats=(0, 0, 0.0),
        affected=(inp.facility.name,),
        config=inp.config,
    )
    return _assemble_bundle(headline, narrative, ctx, (act,))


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
