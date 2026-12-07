"""FEFO batch-level expiry intelligence and avoidable wastage quantification."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import NotRequired, TypedDict, Unpack

import numpy as np

from app.domain.config import DEFAULT_DOMAIN_CONFIG, DomainConfig
from app.domain.types import (
    BatchExpiryResult,
    BatchInput,
    ExpiryAction,
    ForecastMethod,
    ForecastResult,
    MedicineInput,
)


@dataclass(frozen=True)
class BatchExpiryRequest:
    """Inputs for evaluating deterministic FEFO expiry wastage across batches."""

    batches: list[BatchInput]
    forecast: ForecastResult
    medicine: MedicineInput
    as_of_date: date
    donor_has_surplus: bool
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG


class BatchExpiryKwargs(TypedDict):
    """Keyword-argument contract for ``evaluate_batch_expiry``."""

    batches: list[BatchInput]
    forecast: ForecastResult
    medicine: MedicineInput
    as_of_date: date
    donor_has_surplus: bool
    config: NotRequired[DomainConfig]


def _expired_batch_result(
    batch: BatchInput, days_left: int, medicine: MedicineInput
) -> BatchExpiryResult:
    avail = batch.available_quantity
    return BatchExpiryResult(
        batch_id=batch.id,
        batch_code=batch.batch_code,
        facility_id=batch.facility_id,
        medicine_id=batch.medicine_id,
        usable_quantity=0,
        expiry_date=batch.expiry_date,
        days_to_expiry=days_left,
        projected_consumed_before_expiry=0.0,
        units_at_risk=avail,
        cost_at_risk=round(avail * medicine.unit_cost, 2),
        recommended_action=ExpiryAction.FLAG_FOR_DISPOSAL,
    )


def _usable_batch_result(
    batch: BatchInput,
    consumed_val: float,
    days_left: int,
    req: BatchExpiryRequest,
) -> BatchExpiryResult:
    avail = batch.available_quantity
    consumed = min(float(avail), consumed_val)
    units_at_risk = max(0, int(math.ceil(avail - consumed - 1e-6)))
    action = _classify_expiry_action(
        days_left=days_left,
        units_at_risk=units_at_risk,
        donor_has_surplus=req.donor_has_surplus,
        config=req.config,
    )
    return BatchExpiryResult(
        batch_id=batch.id,
        batch_code=batch.batch_code,
        facility_id=batch.facility_id,
        medicine_id=batch.medicine_id,
        usable_quantity=avail,
        expiry_date=batch.expiry_date,
        days_to_expiry=days_left,
        projected_consumed_before_expiry=round(consumed, 2),
        units_at_risk=units_at_risk,
        cost_at_risk=round(units_at_risk * req.medicine.unit_cost, 2),
        recommended_action=action,
    )


def evaluate_batch_expiry_request(req: BatchExpiryRequest) -> list[BatchExpiryResult]:
    """Simulate deterministic P50 FEFO consumption across batches to flag expiry wastage."""
    sorted_batches = sorted(req.batches, key=lambda b: (b.expiry_date, b.id))
    results: list[BatchExpiryResult] = []
    usable: list[BatchInput] = []
    for batch in sorted_batches:
        days_left = (batch.expiry_date - req.as_of_date).days
        if days_left <= 0:
            results.append(_expired_batch_result(batch, days_left, req.medicine))
        elif batch.available_quantity > 0:
            usable.append(batch)
    if not usable:
        return results
    consumed_by_id = _simulate_fefo_consumption_by_batch(
        usable, req.forecast, req.as_of_date, req.config
    )
    for batch in usable:
        days_left = (batch.expiry_date - req.as_of_date).days
        results.append(_usable_batch_result(batch, consumed_by_id[batch.id], days_left, req))
    return results


def evaluate_batch_expiry(**kwargs: Unpack[BatchExpiryKwargs]) -> list[BatchExpiryResult]:
    """Simulate deterministic P50 FEFO consumption across batches to flag expiry wastage."""
    return evaluate_batch_expiry_request(BatchExpiryRequest(**kwargs))


def _simulate_fefo_consumption_by_batch(
    usable: list[BatchInput],
    forecast: ForecastResult,
    as_of_date: date,
    config: DomainConfig,
) -> dict[int, float]:
    consumed: dict[int, float] = {b.id: 0.0 for b in usable}
    if forecast.method == ForecastMethod.INSUFFICIENT_HISTORY or not forecast.daily_p50:
        return consumed
    max_batch_days = max((b.expiry_date - as_of_date).days for b in usable)
    sim_horizon = min(config.expiry_horizon_days, max_batch_days)
    tail_rate = float(np.mean(forecast.daily_p50[-7:]))
    rem = [float(b.available_quantity) for b in usable]
    exp_days = [(b.expiry_date - as_of_date).days for b in usable]
    for day in range(1, sim_horizon + 1):
        need = forecast.daily_p50[day - 1] if day <= len(forecast.daily_p50) else tail_rate
        for idx, batch in enumerate(usable):
            if exp_days[idx] < day or rem[idx] <= 0.0 or need <= 0.0:
                continue
            take = min(rem[idx], need)
            rem[idx] -= take
            need -= take
            consumed[batch.id] += take
    return consumed


def _classify_expiry_action(
    *,
    days_left: int,
    units_at_risk: int,
    donor_has_surplus: bool,
    config: DomainConfig,
) -> ExpiryAction:
    if units_at_risk <= 0:
        return ExpiryAction.NO_ACTION
    if days_left < config.expiry_imminent_disposal_days:
        return ExpiryAction.FLAG_FOR_DISPOSAL
    if donor_has_surplus and days_left >= config.min_transfer_shelf_life_days + 1:
        return ExpiryAction.REDISTRIBUTE
    if days_left <= config.expiry_prioritise_days:
        return ExpiryAction.PRIORITISE_USE
    return ExpiryAction.REDUCE_NEXT_ORDER
