"""FEFO usable-only depletion simulation and vectorised Monte Carlo stockout risk."""

from __future__ import annotations

import math
from datetime import date

import numpy as np
from numpy.typing import NDArray

from app.domain.config import DEFAULT_DOMAIN_CONFIG, DomainConfig
from app.domain.fefo_helpers import (
    add_days,
    classify_stockout_risk,
    compute_safety_stock,
    simulate_receiver_consumable_before_expiry,
    usable_batches_fefo,
)
from app.domain.types import (
    BatchInput,
    ForecastMethod,
    ForecastResult,
    LeadTimeInput,
    MedicineInput,
    StockoutRiskResult,
)

__all__ = [
    "add_days",
    "classify_stockout_risk",
    "compute_safety_stock",
    "evaluate_stockout_risk",
    "simulate_receiver_consumable_before_expiry",
]


def _resolve_on_order_day(lead_time: LeadTimeInput, as_of_date: date, horizon: int) -> int | None:
    exp = lead_time.expected_delivery_date
    if lead_time.on_order_quantity > 0 and exp is not None and exp > as_of_date:
        delta = (exp - as_of_date).days
        return delta if 1 <= delta <= horizon else None
    return None


def _init_fefo_arrays(
    usable_batches: list[BatchInput],
    n_trials: int,
    as_of_date: date,
    on_order_day: int | None,
    shelf_life_days: int,
) -> tuple[NDArray[np.float64], NDArray[np.int64]]:
    n_slots = len(usable_batches) + (1 if on_order_day is not None else 0)
    batch_rem = np.zeros((n_trials, n_slots), dtype=np.float64)
    batch_exp = np.zeros(n_slots, dtype=np.int64)
    for k, batch in enumerate(usable_batches):
        batch_rem[:, k] = float(batch.available_quantity)
        batch_exp[k] = (batch.expiry_date - as_of_date).days
    if on_order_day is not None:
        batch_exp[n_slots - 1] = on_order_day + shelf_life_days
    return batch_rem, batch_exp


def _step_fefo_day(
    batch_rem: NDArray[np.float64],
    batch_exp: NDArray[np.int64],
    demand: NDArray[np.float64],
    day: int,
    on_order_day: int | None,
    on_order_qty: int,
    active: NDArray[np.bool_],
    stockout_days: NDArray[np.float64],
) -> None:
    expired_cols = batch_exp < day
    if np.any(expired_cols):
        batch_rem[:, expired_cols] = 0.0
    if on_order_day is not None and day == on_order_day:
        batch_rem[:, -1] += float(on_order_qty)
    avail_before = np.sum(batch_rem, axis=1)
    remaining = demand.copy()
    for k in range(batch_rem.shape[1]):
        if np.all(batch_rem[:, k] <= 0.0):
            continue
        taken = np.minimum(batch_rem[:, k], remaining)
        batch_rem[:, k] -= taken
        remaining -= taken
    avail_after = np.sum(batch_rem, axis=1)
    depleted = active & ((remaining > 1e-9) | (avail_after <= 1e-9))
    if np.any(depleted):
        safe_d = np.where(demand > 1e-9, demand, 1.0)
        frac = np.clip(avail_before / safe_d, 0.0, 1.0)
        stockout_days[depleted] = (day - 1) + frac[depleted]
        active[depleted] = False


def _simulate_fefo_vectorised(
    *,
    usable_batches: list[BatchInput],
    demand_matrix: NDArray[np.float64],
    as_of_date: date,
    lead_time: LeadTimeInput,
    shelf_life_days: int,
) -> NDArray[np.float64]:
    """Run vectorised FEFO depletion over (M trials, H days), returning fractional stockout day."""
    n_trials, horizon = demand_matrix.shape
    on_order_day = _resolve_on_order_day(lead_time, as_of_date, horizon)
    if not usable_batches and on_order_day is None:
        return np.zeros(n_trials, dtype=np.float64)
    batch_rem, batch_exp = _init_fefo_arrays(
        usable_batches, n_trials, as_of_date, on_order_day, shelf_life_days
    )
    stockout_days = np.full(n_trials, float(horizon + 1), dtype=np.float64)
    active = np.ones(n_trials, dtype=bool)
    for day in range(1, horizon + 1):
        _step_fefo_day(
            batch_rem,
            batch_exp,
            demand_matrix[:, day - 1],
            day,
            on_order_day,
            lead_time.on_order_quantity,
            active,
            stockout_days,
        )
        if not np.any(active):
            break
    return stockout_days


def _deterministic_p50_trajectory(
    usable_batches: list[BatchInput],
    daily_p50: tuple[float, ...],
    as_of_date: date,
    lead_time: LeadTimeInput,
    shelf_life_days: int,
) -> tuple[float, ...]:
    rem = [float(b.available_quantity) for b in usable_batches]
    exp_days = [(b.expiry_date - as_of_date).days for b in usable_batches]
    on_order_day = _resolve_on_order_day(lead_time, as_of_date, len(daily_p50))
    trajectory: list[float] = []
    for day, demand in enumerate(daily_p50, start=1):
        for idx, exp in enumerate(exp_days):
            if exp < day:
                rem[idx] = 0.0
        if on_order_day is not None and day == on_order_day:
            rem.append(float(lead_time.on_order_quantity))
            exp_days.append(day + shelf_life_days)
        need = demand
        for idx in range(len(rem)):
            if rem[idx] <= 0.0 or need <= 0.0:
                continue
            take = min(rem[idx], need)
            rem[idx] -= take
            need -= take
        trajectory.append(round(sum(rem), 2))
    return tuple(trajectory)


def _format_percentile(val: float, horizon: int) -> tuple[float | None, bool]:
    if not math.isfinite(val) or val > float(horizon):
        return None, True
    return round(val, 2), False


def _sample_lead_times(
    lead_time: LeadTimeInput, horizon: int, mc_trials: int, rng: np.random.Generator
) -> NDArray[np.float64]:
    if lead_time.std_lead_time_days > 0.0:
        return np.clip(
            rng.normal(lead_time.mean_lead_time_days, lead_time.std_lead_time_days, size=mc_trials),
            1.0,
            float(horizon),
        )
    return np.full(
        mc_trials, min(float(horizon), max(1.0, lead_time.mean_lead_time_days)), dtype=np.float64
    )


def _insufficient_stockout_result(
    forecast: ForecastResult, usable_stock: int, expired_excluded: int, config: DomainConfig
) -> StockoutRiskResult:
    horizon, zero = config.analysis_horizon_days, usable_stock <= 0
    risk = classify_stockout_risk(
        stockout_probability=1.0 if zero else None,
        days_to_stockout_p50=0.0 if zero else None,
        usable_stock=usable_stock,
        has_sufficient_history=False,
        config=config,
    )
    label = "0.0 days (out of stock)" if zero else "Unknown (insufficient consumption history)"
    val = 0.0 if zero else None
    traj = tuple(float(usable_stock) for _ in range(horizon))
    return StockoutRiskResult(
        forecast.facility_id,
        forecast.medicine_id,
        usable_stock,
        expired_excluded,
        0.0,
        val,
        val,
        val,
        False,
        False,
        False,
        horizon,
        label,
        1.0 if zero else None,
        risk,
        forecast.method,
        forecast.confidence,
        forecast.data_quality_flags,
        traj,
    )


def _build_mc_result(
    forecast: ForecastResult,
    counts: tuple[int, int, float],
    stockout_days: NDArray[np.float64],
    lt_samples: NDArray[np.float64],
    traj: tuple[float, ...],
    config: DomainConfig,
) -> StockoutRiskResult:
    usable_stock, expired_excluded, safety = counts
    horizon = config.analysis_horizon_days
    prob = round(float(np.mean(stockout_days < lt_samples)), 4)
    r10, r50, r90 = np.percentile(stockout_days, [10, 50, 90])
    p10, c10 = _format_percentile(float(r10), horizon)
    p50, c50 = _format_percentile(float(r50), horizon)
    p90, c90 = _format_percentile(float(r90), horizon)
    label = (
        f"No stockout within {horizon}-day horizon" if (c50 or p50 is None) else f"{p50:.1f} days"
    )
    risk = classify_stockout_risk(
        stockout_probability=prob,
        days_to_stockout_p50=p50,
        usable_stock=usable_stock,
        has_sufficient_history=True,
        config=config,
    )
    return StockoutRiskResult(
        forecast.facility_id,
        forecast.medicine_id,
        usable_stock,
        expired_excluded,
        safety,
        p10,
        p50,
        p90,
        c10,
        c50,
        c90,
        horizon,
        label,
        prob,
        risk,
        forecast.method,
        forecast.confidence,
        forecast.data_quality_flags,
        traj,
    )


def evaluate_stockout_risk(
    *,
    forecast: ForecastResult,
    batches: list[BatchInput],
    lead_time: LeadTimeInput,
    medicine: MedicineInput,
    as_of_date: date,
    rng: np.random.Generator,
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG,
) -> StockoutRiskResult:
    """Simulate FEFO depletion and Monte Carlo stockout probability over the unified horizon."""
    usable_batches, expired_excluded = usable_batches_fefo(batches, as_of_date)
    usable_stock = sum(b.available_quantity for b in usable_batches)
    if forecast.method == ForecastMethod.INSUFFICIENT_HISTORY:
        return _insufficient_stockout_result(forecast, usable_stock, expired_excluded, config)
    safety = compute_safety_stock(
        daily_demand_mean=forecast.mean_daily_demand,
        daily_demand_std=forecast.daily_residual_std,
        lead_time=lead_time,
        criticality=medicine.criticality,
        config=config,
    )
    boot_arr = np.asarray(forecast.bootstrap_paths, dtype=np.float64)
    demand_matrix = boot_arr[rng.integers(0, boot_arr.shape[0], size=config.mc_trials)]
    stockout_days = _simulate_fefo_vectorised(
        usable_batches=usable_batches,
        demand_matrix=demand_matrix,
        as_of_date=as_of_date,
        lead_time=lead_time,
        shelf_life_days=medicine.shelf_life_days,
    )
    lt_samples = _sample_lead_times(lead_time, config.analysis_horizon_days, config.mc_trials, rng)
    traj = _deterministic_p50_trajectory(
        usable_batches, forecast.daily_p50, as_of_date, lead_time, medicine.shelf_life_days
    )
    return _build_mc_result(
        forecast, (usable_stock, expired_excluded, safety), stockout_days, lt_samples, traj, config
    )
