"""Pure domain input validation and explicit missing-day time-series preparation."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import TypedDict, Unpack

import numpy as np
from numpy.typing import NDArray

from app.domain.config import DEFAULT_DOMAIN_CONFIG, DomainConfig
from app.domain.types import (
    BatchInput,
    ConsumptionPoint,
    FacilityInput,
    LeadTimeInput,
    MedicineInput,
)


class DomainValidationError(ValueError):
    """Raised when generated or supplied domain data violates structural invariants."""


@dataclass(frozen=True)
class PreparedSeries:
    """Validated daily consumption array aligned to a contiguous calendar grid."""

    facility_id: int
    medicine_id: int
    raw_with_nans: NDArray[np.float64]
    imputed_values: NDArray[np.float64]
    observed_days: int
    missing_days: int
    zero_ratio: float
    nonzero_days: int
    flags: tuple[str, ...]


@dataclass(frozen=True)
class NetworkValidationInput:
    """Network entity bundle validated for structural invariants."""

    facilities: list[FacilityInput]
    medicines: list[MedicineInput]
    batches: list[BatchInput]
    consumption_by_pair: dict[tuple[int, int], list[ConsumptionPoint]]
    lead_times: dict[tuple[int, int], LeadTimeInput]
    as_of_date: date


class NetworkValidationKwargs(TypedDict):
    """Keyword-argument contract for ``validate_network_inputs``."""

    facilities: list[FacilityInput]
    medicines: list[MedicineInput]
    batches: list[BatchInput]
    consumption_by_pair: dict[tuple[int, int], list[ConsumptionPoint]]
    lead_times: dict[tuple[int, int], LeadTimeInput]
    as_of_date: date


@dataclass(frozen=True)
class _ImputeContext:
    raw: NDArray[np.float64]
    observed_vals: NDArray[np.float64]
    start_date: date
    weekday_buckets: dict[int, list[float]]
    is_intermittent: bool


def validate_network_input_bundle(inp: NetworkValidationInput) -> None:
    """Reject negative values, duplicates, impossible dates, and unknown references."""
    fac_ids = _validate_facilities(inp.facilities)
    med_ids = _validate_medicines(inp.medicines)
    _validate_batches(inp.batches, fac_ids, med_ids)
    _validate_consumption(inp.consumption_by_pair, fac_ids, med_ids, inp.as_of_date)
    _validate_lead_times(inp.lead_times, fac_ids, med_ids)


def validate_network_inputs(**kwargs: Unpack[NetworkValidationKwargs]) -> None:
    """Reject negative values, duplicates, impossible dates, and unknown references."""
    validate_network_input_bundle(NetworkValidationInput(**kwargs))


def _validate_facilities(facilities: list[FacilityInput]) -> set[int]:
    ids: set[int] = set()
    codes: set[str] = set()
    for fac in facilities:
        if fac.id in ids or fac.code in codes:
            raise DomainValidationError(f"Duplicate facility detected: {fac.code}")
        if fac.storage_capacity_units <= 0 or fac.vehicle_capacity_units <= 0:
            raise DomainValidationError(f"Facility capacity must be positive: {fac.code}")
        if not (-90.0 <= fac.latitude <= 90.0 and -180.0 <= fac.longitude <= 180.0):
            raise DomainValidationError(f"Invalid coordinates for facility: {fac.code}")
        ids.add(fac.id)
        codes.add(fac.code)
    return ids


def _validate_medicines(medicines: list[MedicineInput]) -> set[int]:
    ids: set[int] = set()
    codes: set[str] = set()
    for med in medicines:
        if med.id in ids or med.code in codes:
            raise DomainValidationError(f"Duplicate medicine detected: {med.code}")
        if med.pack_size <= 0 or med.moq <= 0 or med.shelf_life_days <= 0 or med.unit_cost < 0:
            raise DomainValidationError(f"Invalid medicine specification: {med.code}")
        ids.add(med.id)
        codes.add(med.code)
    return ids


def _validate_batches(batches: list[BatchInput], fac_ids: set[int], med_ids: set[int]) -> None:
    seen_codes: set[tuple[int, int, str]] = set()
    for batch in batches:
        if batch.facility_id not in fac_ids or batch.medicine_id not in med_ids:
            raise DomainValidationError(f"Batch {batch.batch_code} references unknown entity.")
        key = (batch.facility_id, batch.medicine_id, batch.batch_code)
        if key in seen_codes:
            raise DomainValidationError(f"Duplicate batch code: {batch.batch_code}")
        seen_codes.add(key)
        if batch.quantity_on_hand < 0 or batch.reserved_quantity < 0:
            raise DomainValidationError(f"Negative batch quantity: {batch.batch_code}")
        if batch.reserved_quantity > batch.quantity_on_hand:
            raise DomainValidationError(f"Reserved exceeds on-hand for batch: {batch.batch_code}")
        if batch.expiry_date < batch.received_date:
            raise DomainValidationError(f"Impossible batch dates: {batch.batch_code}")


def _validate_consumption(
    consumption_by_pair: dict[tuple[int, int], list[ConsumptionPoint]],
    fac_ids: set[int],
    med_ids: set[int],
    as_of_date: date,
) -> None:
    for (fac_id, med_id), points in consumption_by_pair.items():
        if fac_id not in fac_ids or med_id not in med_ids:
            raise DomainValidationError(
                f"Consumption references unknown pair ({fac_id}, {med_id})."
            )
        seen_dates: set[date] = set()
        for pt in points:
            if pt.consumption_date in seen_dates:
                raise DomainValidationError(
                    f"Duplicate consumption date {pt.consumption_date} for ({fac_id}, {med_id})."
                )
            if pt.consumption_date > as_of_date:
                raise DomainValidationError(
                    f"Future consumption date {pt.consumption_date} exceeds as_of_date."
                )
            if pt.quantity_consumed < 0 or not np.isfinite(pt.quantity_consumed):
                raise DomainValidationError(
                    f"Invalid consumption value on {pt.consumption_date} for ({fac_id}, {med_id})."
                )
            seen_dates.add(pt.consumption_date)


def _validate_lead_times(
    lead_times: dict[tuple[int, int], LeadTimeInput], fac_ids: set[int], med_ids: set[int]
) -> None:
    for (fac_id, med_id), lt in lead_times.items():
        if fac_id not in fac_ids or med_id not in med_ids:
            raise DomainValidationError(f"Lead time references unknown pair ({fac_id}, {med_id}).")
        if lt.mean_lead_time_days <= 0 or lt.std_lead_time_days < 0 or lt.on_order_quantity < 0:
            raise DomainValidationError(f"Invalid lead-time parameters for ({fac_id}, {med_id}).")


def _build_calendar_grid(
    by_date: dict[date, float], as_of_date: date
) -> tuple[date, NDArray[np.float64], dict[int, list[float]]]:
    start_date = min(by_date)
    total_span = (as_of_date - start_date).days + 1
    raw = np.full(total_span, np.nan, dtype=np.float64)
    weekday_buckets: dict[int, list[float]] = defaultdict(list)
    for offset in range(total_span):
        day = start_date + timedelta(days=offset)
        val = by_date.get(day)
        if val is not None:
            raw[offset] = val
            weekday_buckets[day.weekday()].append(val)
    return start_date, raw, weekday_buckets


def _impute_missing_days(
    ctx: _ImputeContext,
    config: DomainConfig,
) -> tuple[NDArray[np.float64], list[str]]:
    imputed = ctx.raw.copy()
    total_span = ctx.raw.size
    missing_days = int(total_span - ctx.observed_vals.size)
    extra_flags: list[str] = []
    if missing_days == 0:
        return imputed, extra_flags
    if ctx.is_intermittent:
        extra_flags.append("MISSING_DAYS_SKIPPED_INTERMITTENT")
        imputed[np.isnan(imputed)] = 0.0
    else:
        extra_flags.append("MISSING_DAYS_IMPUTED")
        overall_median = float(np.median(ctx.observed_vals))
        for offset in range(total_span):
            if np.isnan(imputed[offset]):
                wd = (ctx.start_date + timedelta(days=offset)).weekday()
                bucket = ctx.weekday_buckets.get(wd)
                imputed[offset] = float(np.median(bucket)) if bucket else overall_median
    if missing_days / total_span > config.high_missing_ratio_threshold:
        extra_flags.append("HIGH_MISSING_DATA")
    return imputed, extra_flags


def _history_flags(obs_days: int, is_int: bool, config: DomainConfig) -> list[str]:
    if obs_days < config.min_history_days:
        return ["INSUFFICIENT_HISTORY"]
    return ["INTERMITTENT_DEMAND"] if is_int else []


def _window_points(
    points: list[ConsumptionPoint], as_of_date: date, config: DomainConfig
) -> dict[date, float]:
    earliest = as_of_date - timedelta(days=config.history_lookback_days - 1)
    return {
        pt.consumption_date: float(pt.quantity_consumed)
        for pt in points
        if earliest <= pt.consumption_date <= as_of_date
    }


def prepare_daily_series(
    *,
    facility_id: int,
    medicine_id: int,
    points: list[ConsumptionPoint],
    as_of_date: date,
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG,
) -> PreparedSeries:
    """Align consumption records to a daily grid and apply explicit missing-day rules."""
    by_date = _window_points(points, as_of_date, config)
    if not by_date:
        empty = np.array([], dtype=np.float64)
        return PreparedSeries(
            facility_id, medicine_id, empty, empty, 0, 0, 1.0, 0, ("INSUFFICIENT_HISTORY",)
        )
    start_date, raw, weekday_buckets = _build_calendar_grid(by_date, as_of_date)
    obs = raw[~np.isnan(raw)]
    obs_days, miss_days = int(obs.size), int(raw.size - obs.size)
    nonzero_days = int(np.sum(obs > 0.0))
    zero_ratio = float(np.mean(obs == 0.0)) if obs_days > 0 else 1.0
    is_int = zero_ratio >= config.intermittent_zero_ratio
    flags = _history_flags(obs_days, is_int, config)
    ctx = _ImputeContext(raw, obs, start_date, weekday_buckets, is_int)
    imputed, miss_flags = _impute_missing_days(ctx, config)
    return PreparedSeries(
        facility_id,
        medicine_id,
        raw,
        imputed,
        obs_days,
        miss_days,
        zero_ratio,
        nonzero_days,
        tuple(flags + miss_flags),
    )
