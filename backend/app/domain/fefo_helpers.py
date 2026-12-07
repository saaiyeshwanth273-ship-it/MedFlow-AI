"""Pure FEFO helper calculations: unified safety stock, risk tiers, & receiver consumability."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import TypedDict, Unpack

import numpy as np

from app.domain.config import DEFAULT_DOMAIN_CONFIG, DomainConfig
from app.domain.types import BatchInput, Criticality, LeadTimeInput, RiskLevel


@dataclass(frozen=True)
class ReceiverConsumabilityInput:
    """Inputs for simulating receiver consumption of an incoming batch before its expiry."""

    existing_batches: list[BatchInput]
    incoming_expiry_date: date
    incoming_qty: int
    arrival_date: date
    daily_p50: tuple[float, ...]
    as_of_date: date


class ReceiverConsumabilityKwargs(TypedDict):
    """Keyword-argument contract for ``simulate_receiver_consumable_before_expiry``."""

    existing_batches: list[BatchInput]
    incoming_expiry_date: date
    incoming_qty: int
    arrival_date: date
    daily_p50: tuple[float, ...]
    as_of_date: date


def compute_safety_stock(
    *,
    daily_demand_mean: float,
    daily_demand_std: float,
    lead_time: LeadTimeInput,
    criticality: Criticality,
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG,
) -> float:
    """Single unified safety-stock formula used identically in redistribution and procurement."""
    z = config.z_service_vital if criticality == Criticality.VITAL else config.z_service_default
    variance = (lead_time.mean_lead_time_days * (daily_demand_std**2)) + (
        (daily_demand_mean**2) * (lead_time.std_lead_time_days**2)
    )
    return round(z * math.sqrt(max(0.0, variance)), 4)


def classify_stockout_risk(
    *,
    stockout_probability: float | None,
    days_to_stockout_p50: float | None,
    usable_stock: int,
    has_sufficient_history: bool,
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG,
) -> RiskLevel:
    """Map stockout probability and median survival days to configurable risk tiers."""
    if not has_sufficient_history:
        return RiskLevel.CRITICAL if usable_stock <= 0 else RiskLevel.UNKNOWN
    if usable_stock <= 0:
        return RiskLevel.CRITICAL
    prob = stockout_probability if stockout_probability is not None else 0.0
    dts = days_to_stockout_p50 if days_to_stockout_p50 is not None else float("inf")
    if prob >= config.risk_critical_prob or dts <= config.risk_critical_days:
        return RiskLevel.CRITICAL
    if prob >= config.risk_high_prob or dts <= config.risk_high_days:
        return RiskLevel.HIGH
    if prob >= config.risk_medium_prob or dts <= config.risk_medium_days:
        return RiskLevel.MEDIUM
    return RiskLevel.LOW


def usable_batches_fefo(
    batches: list[BatchInput], as_of_date: date
) -> tuple[list[BatchInput], int]:
    """Partition batches into FEFO-sorted usable batches and excluded expired units."""
    expired_units = sum(b.available_quantity for b in batches if b.expiry_date <= as_of_date)
    usable = sorted(
        [b for b in batches if b.expiry_date > as_of_date and b.available_quantity > 0],
        key=lambda b: (b.expiry_date, b.id),
    )
    return usable, expired_units


def _consume_slots_for_day(
    slots: list[tuple[int, float, bool]], day: int, need: float
) -> tuple[list[tuple[int, float, bool]], float]:
    updated: list[tuple[int, float, bool]] = []
    consumed_incoming = 0.0
    for exp_d, qty, is_inc in slots:
        if exp_d < day or qty <= 0.0:
            continue
        take = min(qty, need)
        qty -= take
        need -= take
        if is_inc:
            consumed_incoming += take
        if qty > 1e-9:
            updated.append((exp_d, qty, is_inc))
    return updated, consumed_incoming


def simulate_receiver_consumable_for_input(req: ReceiverConsumabilityInput) -> int:
    """Compute how many units of an incoming batch the receiver consumes before its expiry."""
    if req.incoming_qty <= 0 or req.incoming_expiry_date <= req.arrival_date:
        return 0
    arrival_day = max(0, (req.arrival_date - req.as_of_date).days)
    expiry_day = (req.incoming_expiry_date - req.as_of_date).days
    if expiry_day <= arrival_day:
        return 0
    usable_existing, _ = usable_batches_fefo(req.existing_batches, req.as_of_date)
    slots: list[tuple[int, float, bool]] = [
        ((b.expiry_date - req.as_of_date).days, float(b.available_quantity), False)
        for b in usable_existing
    ]
    tail_rate = float(np.mean(req.daily_p50[-7:])) if req.daily_p50 else 0.0
    consumed_incoming, inserted = 0.0, False
    for day in range(1, expiry_day + 1):
        if not inserted and day > arrival_day:
            slots.append((expiry_day, float(req.incoming_qty), True))
            slots.sort(key=lambda s: (s[0], 1 if s[2] else 0))
            inserted = True
        need = req.daily_p50[day - 1] if day <= len(req.daily_p50) else tail_rate
        slots, inc_taken = _consume_slots_for_day(slots, day, need)
        consumed_incoming += inc_taken
    return min(req.incoming_qty, int(math.floor(consumed_incoming + 1e-6)))


def simulate_receiver_consumable_before_expiry(
    **kwargs: Unpack[ReceiverConsumabilityKwargs],
) -> int:
    """Compute how many units of an incoming batch the receiver consumes before its expiry."""
    return simulate_receiver_consumable_for_input(ReceiverConsumabilityInput(**kwargs))


def add_days(base_date: date, days: int) -> date:
    """Pure calendar helper returning base_date shifted by integer days."""
    return base_date + timedelta(days=days)


def resolve_on_order_day(lead_time: LeadTimeInput, as_of_date: date, horizon: int) -> int | None:
    """Return 1-indexed arrival day within horizon for an in-transit supplier order, else None."""
    exp = lead_time.expected_delivery_date
    if lead_time.on_order_quantity > 0 and exp is not None and exp > as_of_date:
        delta = (exp - as_of_date).days
        return delta if 1 <= delta <= horizon else None
    return None


def _format_percentile(val: float, horizon: int) -> tuple[float | None, bool]:
    if not math.isfinite(val) or val > float(horizon):
        return None, True
    return round(val, 2), False


def summarize_percentiles(
    r10: float, r50: float, r90: float, horizon: int
) -> tuple[float | None, float | None, float | None, bool, bool, bool, str]:
    """Convert raw P10/P50/P90 stockout days into right-censored values and display label."""
    p10, c10 = _format_percentile(r10, horizon)
    p50, c50 = _format_percentile(r50, horizon)
    p90, c90 = _format_percentile(r90, horizon)
    lbl = f"No stockout within {horizon}-day horizon" if (c50 or p50 is None) else f"{p50:.1f} days"
    return p10, p50, p90, c10, c50, c90, lbl
