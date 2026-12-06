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
    on_order_day: int | None = None
    if (
        lead_time.on_order_quantity > 0
        and lead_time.expected_delivery_date is not None
        and lead_time.expected_delivery_date > as_of_date
    ):
        delta = (lead_time.expected_delivery_date - as_of_date).days
        if 1 <= delta <= horizon:
            on_order_day = delta

    n_slots = len(usable_batches) + (1 if on_order_day is not None else 0)
    if n_slots == 0:
        return np.zeros(n_trials, dtype=np.float64)

    batch_rem = np.zeros((n_trials, n_slots), dtype=np.float64)
    batch_exp_days = np.zeros(n_slots, dtype=np.int64)
    for k, batch in enumerate(usable_batches):
        batch_rem[:, k] = float(batch.available_quantity)
        batch_exp_days[k] = (batch.expiry_date - as_of_date).days
    if on_order_day is not None:
        batch_exp_days[n_slots - 1] = on_order_day + shelf_life_days

    stockout_days = np.full(n_trials, float(horizon + 1), dtype=np.float64)
    active = np.ones(n_trials, dtype=bool)

    for day in range(1, horizon + 1):
        expired_cols = batch_exp_days < day
        if np.any(expired_cols):
            batch_rem[:, expired_cols] = 0.0
        if on_order_day is not None and day == on_order_day:
            batch_rem[:, n_slots - 1] += float(lead_time.on_order_quantity)

        demand = demand_matrix[:, day - 1]
        avail_before = np.sum(batch_rem, axis=1)
        remaining_demand = demand.copy()
        for k in range(n_slots):
            if np.all(batch_rem[:, k] <= 0.0):
                continue
            taken = np.minimum(batch_rem[:, k], remaining_demand)
            batch_rem[:, k] -= taken
            remaining_demand -= taken

        avail_after = np.sum(batch_rem, axis=1)
        depleted_now = active & ((remaining_demand > 1e-9) | (avail_after <= 1e-9))
        if np.any(depleted_now):
            safe_demand = np.where(demand > 1e-9, demand, 1.0)
            frac = np.clip(avail_before / safe_demand, 0.0, 1.0)
            stockout_days[depleted_now] = (day - 1) + frac[depleted_now]
            active[depleted_now] = False
        if not np.any(active):
            break

    return stockout_days


def _deterministic_p50_trajectory(
    *,
    usable_batches: list[BatchInput],
    daily_p50: tuple[float, ...],
    as_of_date: date,
    lead_time: LeadTimeInput,
    shelf_life_days: int,
) -> tuple[float, ...]:
    rem = [float(b.available_quantity) for b in usable_batches]
    exp_days = [(b.expiry_date - as_of_date).days for b in usable_batches]
    on_order_day: int | None = None
    if (
        lead_time.on_order_quantity > 0
        and lead_time.expected_delivery_date is not None
        and lead_time.expected_delivery_date > as_of_date
    ):
        on_order_day = (lead_time.expected_delivery_date - as_of_date).days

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


def _insufficient_stockout_result(
    forecast: ForecastResult, usable_stock: int, expired_excluded: int, config: DomainConfig
) -> StockoutRiskResult:
    horizon = config.analysis_horizon_days
    risk = classify_stockout_risk(
        stockout_probability=1.0 if usable_stock <= 0 else None,
        days_to_stockout_p50=0.0 if usable_stock <= 0 else None,
        usable_stock=usable_stock,
        has_sufficient_history=False,
        config=config,
    )
    label = (
        "0.0 days (out of stock)"
        if usable_stock <= 0
        else "Unknown (insufficient consumption history)"
    )
    return StockoutRiskResult(
        facility_id=forecast.facility_id,
        medicine_id=forecast.medicine_id,
        usable_stock=usable_stock,
        expired_stock_excluded=expired_excluded,
        safety_stock=0.0,
        days_to_stockout_p10=0.0 if usable_stock <= 0 else None,
        days_to_stockout_p50=0.0 if usable_stock <= 0 else None,
        days_to_stockout_p90=0.0 if usable_stock <= 0 else None,
        censored_p10=False,
        censored_p50=False,
        censored_p90=False,
        horizon_days=horizon,
        days_to_stockout_label=label,
        stockout_probability=1.0 if usable_stock <= 0 else None,
        risk_level=risk,
        forecast_method=forecast.method,
        confidence=forecast.confidence,
        data_quality_flags=forecast.data_quality_flags,
        projected_usable_stock_p50=tuple(float(usable_stock) for _ in range(horizon)),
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
    horizon = config.analysis_horizon_days

    if forecast.method == ForecastMethod.INSUFFICIENT_HISTORY:
        return _insufficient_stockout_result(forecast, usable_stock, expired_excluded, config)

    safety_stock = compute_safety_stock(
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
    lt_samples = (
        np.clip(
            rng.normal(
                lead_time.mean_lead_time_days, lead_time.std_lead_time_days, size=config.mc_trials
            ),
            1.0,
            float(horizon),
        )
        if lead_time.std_lead_time_days > 0.0
        else np.full(
            config.mc_trials,
            min(float(horizon), max(1.0, lead_time.mean_lead_time_days)),
            dtype=np.float64,
        )
    )
    stockout_prob = round(float(np.mean(stockout_days < lt_samples)), 4)
    raw_p10, raw_p50, raw_p90 = np.percentile(stockout_days, [10, 50, 90])
    p10, cens_p10 = _format_percentile(float(raw_p10), horizon)
    p50, cens_p50 = _format_percentile(float(raw_p50), horizon)
    p90, cens_p90 = _format_percentile(float(raw_p90), horizon)

    label = (
        f"No stockout within {horizon}-day horizon"
        if cens_p50 or p50 is None
        else f"{p50:.1f} days"
    )
    risk = classify_stockout_risk(
        stockout_probability=stockout_prob,
        days_to_stockout_p50=p50,
        usable_stock=usable_stock,
        has_sufficient_history=True,
        config=config,
    )
    traj = _deterministic_p50_trajectory(
        usable_batches=usable_batches,
        daily_p50=forecast.daily_p50,
        as_of_date=as_of_date,
        lead_time=lead_time,
        shelf_life_days=medicine.shelf_life_days,
    )
    return StockoutRiskResult(
        facility_id=forecast.facility_id,
        medicine_id=forecast.medicine_id,
        usable_stock=usable_stock,
        expired_stock_excluded=expired_excluded,
        safety_stock=safety_stock,
        days_to_stockout_p10=p10,
        days_to_stockout_p50=p50,
        days_to_stockout_p90=p90,
        censored_p10=cens_p10,
        censored_p50=cens_p50,
        censored_p90=cens_p90,
        horizon_days=horizon,
        days_to_stockout_label=label,
        stockout_probability=stockout_prob,
        risk_level=risk,
        forecast_method=forecast.method,
        confidence=forecast.confidence,
        data_quality_flags=forecast.data_quality_flags,
        projected_usable_stock_p50=traj,
    )
