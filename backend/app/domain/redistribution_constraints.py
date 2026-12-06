"""Hard-constraint validator, donor surplus math, and proposal TTL helper."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

from app.domain.config import DEFAULT_DOMAIN_CONFIG, DomainConfig
from app.domain.depletion import simulate_receiver_consumable_before_expiry
from app.domain.types import (
    BatchInput,
    FacilityInput,
    ForecastMethod,
    ForecastResult,
    MedicineInput,
    StockoutRiskResult,
)


@dataclass(frozen=True)
class TransferCheckContext:
    """Current-state inputs required to validate all 7 hard redistribution constraints."""

    donor: FacilityInput
    receiver: FacilityInput
    medicine: MedicineInput
    donor_batch: BatchInput
    donor_batch_available_qty: int
    donor_usable_stock: int
    donor_safety_stock: float
    donor_remaining_vehicle_capacity: int
    receiver_existing_batches: list[BatchInput]
    receiver_total_storage_used: int
    receiver_forecast: ForecastResult
    receiver_risk: StockoutRiskResult
    distance_km: float
    transit_hours: float
    quantity: int
    as_of_date: date
    expires_on_date: date | None = None


def compute_donor_surplus(
    *,
    usable_stock: int,
    forecast: ForecastResult,
    safety_stock: float,
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG,
) -> int:
    """Surplus = usable stock minus (horizon P50 demand + unified safety stock)."""
    if forecast.method == ForecastMethod.INSUFFICIENT_HISTORY:
        return 0
    horizon_demand = sum(forecast.daily_p50[: config.redistribution_horizon_days])
    return max(0, int(math.floor(usable_stock - (horizon_demand + safety_stock))))


def _check_shelf_and_consumability(
    ctx: TransferCheckContext, total_delivery_days: float, config: DomainConfig
) -> list[str]:
    arrival_offset = max(1, int(math.ceil(total_delivery_days)))
    arrival_date = ctx.as_of_date + timedelta(days=arrival_offset)
    remaining_shelf = (ctx.donor_batch.expiry_date - arrival_date).days
    if remaining_shelf < config.min_transfer_shelf_life_days:
        return ["INSUFFICIENT_REMAINING_SHELF_LIFE"]
    if ctx.quantity <= 0:
        return []
    consumable = simulate_receiver_consumable_before_expiry(
        existing_batches=ctx.receiver_existing_batches,
        incoming_expiry_date=ctx.donor_batch.expiry_date,
        incoming_qty=ctx.quantity,
        arrival_date=arrival_date,
        daily_p50=ctx.receiver_forecast.daily_p50,
        as_of_date=ctx.as_of_date,
    )
    return ["RECEIVER_CANNOT_CONSUME_BEFORE_EXPIRY"] if ctx.quantity > consumable else []


def validate_transfer_constraints(
    ctx: TransferCheckContext,
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG,
) -> list[str]:
    """Verify all 7 hard transfer constraints; empty list means strictly feasible."""
    violations: list[str] = []
    if ctx.quantity <= 0:
        violations.append("QUANTITY_NON_POSITIVE")
    if ctx.donor.id == ctx.receiver.id:
        violations.append("SAME_FACILITY")
    if ctx.expires_on_date is not None and ctx.as_of_date > ctx.expires_on_date:
        violations.append("PROPOSAL_EXPIRED")
    if ctx.donor_batch.expiry_date <= ctx.as_of_date:
        violations.append("BATCH_EXPIRED")
    if ctx.quantity > ctx.donor_batch_available_qty:
        violations.append("EXCEEDS_BATCH_AVAILABLE")
    if (ctx.donor_usable_stock - ctx.quantity) < ctx.donor_safety_stock - 1e-6:
        violations.append("DONOR_BELOW_SAFETY_STOCK")

    total_delivery_days = (ctx.transit_hours / 24.0) + config.dispatch_buffer_days
    if not ctx.receiver_risk.censored_p10:
        p10 = ctx.receiver_risk.days_to_stockout_p10
        if p10 is None or total_delivery_days >= p10:
            violations.append("TRANSIT_EXCEEDS_P10_STOCKOUT")

    violations.extend(_check_shelf_and_consumability(ctx, total_delivery_days, config))
    if ctx.quantity > ctx.donor_remaining_vehicle_capacity:
        violations.append("EXCEEDS_VEHICLE_CAPACITY")
    if ctx.distance_km > config.max_transfer_distance_km:
        violations.append("EXCEEDS_MAX_DISTANCE")
    if ctx.medicine.requires_cold_chain and not (
        ctx.donor.has_cold_chain and ctx.receiver.has_cold_chain
    ):
        violations.append("COLD_CHAIN_INCOMPATIBLE")
    if ctx.receiver_total_storage_used + ctx.quantity > ctx.receiver.storage_capacity_units:
        violations.append("EXCEEDS_RECEIVER_STORAGE")
    return violations


def compute_proposal_expiry_date(
    *,
    as_of_date: date,
    receiver_risk: StockoutRiskResult,
    transit_hours: float,
    batch_expiry_date: date,
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG,
) -> date:
    """Compute simulation-date TTL after which an unapproved proposal expires."""
    eta_days = transit_hours / 24.0
    max_wait_transit = config.proposal_max_ttl_days
    if not receiver_risk.censored_p10 and receiver_risk.days_to_stockout_p10 is not None:
        slack = int(
            math.floor(receiver_risk.days_to_stockout_p10 - eta_days - config.dispatch_buffer_days)
        )
        max_wait_transit = max(1, min(config.proposal_max_ttl_days, slack))
    shelf_slack = (
        (batch_expiry_date - as_of_date).days
        - config.min_transfer_shelf_life_days
        - max(1, int(math.ceil(eta_days + config.dispatch_buffer_days)))
    )
    ttl_days = max(1, min(max_wait_transit, max(1, shelf_slack)))
    return as_of_date + timedelta(days=ttl_days)
