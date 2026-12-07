"""FEFO usable-only depletion simulation and vectorised Monte Carlo stockout risk."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import NotRequired, TypedDict, Unpack

import numpy as np
from numpy.typing import NDArray

from app.domain.config import DEFAULT_DOMAIN_CONFIG, DomainConfig
from app.domain.fefo_helpers import (
    ReceiverConsumabilityInput,
    add_days,
    classify_stockout_risk,
    compute_safety_stock,
    resolve_on_order_day,
    simulate_receiver_consumable_before_expiry,
    simulate_receiver_consumable_for_input,
    summarize_percentiles,
    usable_batches_fefo,
)
from app.domain.types import (
    BatchInput,
    ForecastMethod,
    ForecastResult,
    LeadTimeInput,
    MedicineInput,
    RiskLevel,
    StockoutRiskResult,
)

__all__ = [
    "ReceiverConsumabilityInput",
    "StockoutRiskRequest",
    "add_days",
    "classify_stockout_risk",
    "compute_safety_stock",
    "evaluate_stockout_risk",
    "evaluate_stockout_risk_request",
    "simulate_receiver_consumable_before_expiry",
    "simulate_receiver_consumable_for_input",
]


@dataclass(frozen=True)
class StockoutRiskRequest:
    """Inputs for evaluating FEFO depletion and Monte Carlo stockout risk."""

    forecast: ForecastResult
    batches: list[BatchInput]
    lead_time: LeadTimeInput
    medicine: MedicineInput
    as_of_date: date
    rng: np.random.Generator
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG


class StockoutRiskKwargs(TypedDict):
    """Keyword-argument contract for ``evaluate_stockout_risk``."""

    forecast: ForecastResult
    batches: list[BatchInput]
    lead_time: LeadTimeInput
    medicine: MedicineInput
    as_of_date: date
    rng: np.random.Generator
    config: NotRequired[DomainConfig]


@dataclass(frozen=True)
class _FefoSimState:
    batch_rem: NDArray[np.float64]
    batch_exp: NDArray[np.int64]
    on_order_day: int | None
    on_order_qty: int
    active: NDArray[np.bool_]
    stockout_days: NDArray[np.float64]


@dataclass(frozen=True)
class _McSamples:
    counts: tuple[int, int, float]
    stockout_days: NDArray[np.float64]
    lt_samples: NDArray[np.float64]
    traj: tuple[float, ...]


@dataclass(frozen=True)
class _McOutcome:
    counts: tuple[int, int, float]
    pcts: tuple[float | None, float | None, float | None, bool, bool, bool, str]
    prob: float
    risk: RiskLevel
    horizon: int
    traj: tuple[float, ...]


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
    state: _FefoSimState,
    demand: NDArray[np.float64],
    day: int,
) -> None:
    expired_cols = state.batch_exp < day
    if np.any(expired_cols):
        state.batch_rem[:, expired_cols] = 0.0
    if state.on_order_day is not None and day == state.on_order_day:
        state.batch_rem[:, -1] += float(state.on_order_qty)
    avail_before = np.sum(state.batch_rem, axis=1)
    remaining = demand.copy()
    for k in range(state.batch_rem.shape[1]):
        if np.all(state.batch_rem[:, k] <= 0.0):
            continue
        taken = np.minimum(state.batch_rem[:, k], remaining)
        state.batch_rem[:, k] -= taken
        remaining -= taken
    avail_after = np.sum(state.batch_rem, axis=1)
    depleted = state.active & ((remaining > 1e-9) | (avail_after <= 1e-9))
    if np.any(depleted):
        safe_d = np.where(demand > 1e-9, demand, 1.0)
        frac = np.clip(avail_before / safe_d, 0.0, 1.0)
        state.stockout_days[depleted] = (day - 1) + frac[depleted]
        state.active[depleted] = False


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
    on_order_day = resolve_on_order_day(lead_time, as_of_date, horizon)
    if not usable_batches and on_order_day is None:
        return np.zeros(n_trials, dtype=np.float64)
    batch_rem, batch_exp = _init_fefo_arrays(
        usable_batches, n_trials, as_of_date, on_order_day, shelf_life_days
    )
    state = _FefoSimState(
        batch_rem=batch_rem,
        batch_exp=batch_exp,
        on_order_day=on_order_day,
        on_order_qty=lead_time.on_order_quantity,
        active=np.ones(n_trials, dtype=bool),
        stockout_days=np.full(n_trials, float(horizon + 1), dtype=np.float64),
    )
    for day in range(1, horizon + 1):
        _step_fefo_day(state, demand_matrix[:, day - 1], day)
        if not np.any(state.active):
            break
    return state.stockout_days


def _deterministic_p50_trajectory(
    usable_batches: list[BatchInput],
    daily_p50: tuple[float, ...],
    as_of_date: date,
    lead_time: LeadTimeInput,
    shelf_life_days: int,
) -> tuple[float, ...]:
    rem = [float(b.available_quantity) for b in usable_batches]
    exp_days = [(b.expiry_date - as_of_date).days for b in usable_batches]
    on_order_day = resolve_on_order_day(lead_time, as_of_date, len(daily_p50))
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


def _pack_mc_result(forecast: ForecastResult, outcome: _McOutcome) -> StockoutRiskResult:
    usable_stock, expired_excluded, safety = outcome.counts
    p10, p50, p90, c10, c50, c90, label = outcome.pcts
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
        outcome.horizon,
        label,
        outcome.prob,
        outcome.risk,
        forecast.method,
        forecast.confidence,
        forecast.data_quality_flags,
        outcome.traj,
    )


def _build_mc_result(
    forecast: ForecastResult, samples: _McSamples, config: DomainConfig
) -> StockoutRiskResult:
    usable_stock = samples.counts[0]
    horizon = config.analysis_horizon_days
    prob = round(float(np.mean(samples.stockout_days < samples.lt_samples)), 4)
    r10, r50, r90 = np.percentile(samples.stockout_days, [10, 50, 90])
    pcts = summarize_percentiles(float(r10), float(r50), float(r90), horizon)
    risk = classify_stockout_risk(
        stockout_probability=prob,
        days_to_stockout_p50=pcts[1],
        usable_stock=usable_stock,
        has_sufficient_history=True,
        config=config,
    )
    outcome = _McOutcome(samples.counts, pcts, prob, risk, horizon, samples.traj)
    return _pack_mc_result(forecast, outcome)


def evaluate_stockout_risk_request(req: StockoutRiskRequest) -> StockoutRiskResult:
    """Simulate FEFO depletion and Monte Carlo stockout probability over the unified horizon."""
    usable_batches, expired_excluded = usable_batches_fefo(req.batches, req.as_of_date)
    usable_stock = sum(b.available_quantity for b in usable_batches)
    if req.forecast.method == ForecastMethod.INSUFFICIENT_HISTORY:
        return _insufficient_stockout_result(
            req.forecast, usable_stock, expired_excluded, req.config
        )
    safety = compute_safety_stock(
        daily_demand_mean=req.forecast.mean_daily_demand,
        daily_demand_std=req.forecast.daily_residual_std,
        lead_time=req.lead_time,
        criticality=req.medicine.criticality,
        config=req.config,
    )
    boot_arr = np.asarray(req.forecast.bootstrap_paths, dtype=np.float64)
    demand_matrix = boot_arr[req.rng.integers(0, boot_arr.shape[0], size=req.config.mc_trials)]
    stockout_days = _simulate_fefo_vectorised(
        usable_batches=usable_batches,
        demand_matrix=demand_matrix,
        as_of_date=req.as_of_date,
        lead_time=req.lead_time,
        shelf_life_days=req.medicine.shelf_life_days,
    )
    lt_samples = _sample_lead_times(
        req.lead_time, req.config.analysis_horizon_days, req.config.mc_trials, req.rng
    )
    traj = _deterministic_p50_trajectory(
        usable_batches,
        req.forecast.daily_p50,
        req.as_of_date,
        req.lead_time,
        req.medicine.shelf_life_days,
    )
    samples = _McSamples((usable_stock, expired_excluded, safety), stockout_days, lt_samples, traj)
    return _build_mc_result(req.forecast, samples, req.config)


def evaluate_stockout_risk(**kwargs: Unpack[StockoutRiskKwargs]) -> StockoutRiskResult:
    """Simulate FEFO depletion and Monte Carlo stockout probability over the unified horizon."""
    return evaluate_stockout_risk_request(StockoutRiskRequest(**kwargs))
