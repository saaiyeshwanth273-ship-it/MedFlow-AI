"""Intermittent (Croston-SBA), short-history (EWMA), & empirical bootstrap helpers."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from app.domain.config import DomainConfig
from app.domain.types import ConfidenceLevel, ForecastMethod, ForecastResult
from app.domain.validation import PreparedSeries


@dataclass(frozen=True)
class PathResultInput:
    """Inputs for summarizing bootstrap demand paths into a ForecastResult."""

    prep: PreparedSeries
    method: ForecastMethod
    point_forecast: NDArray[np.float64]
    residuals: NDArray[np.float64]
    paths: NDArray[np.float64]
    extra_flags: tuple[str, ...] = ()


def compute_trend_pct(values: NDArray[np.float64]) -> float:
    """Compare recent 14-day mean against the prior 14-day window."""
    if values.size < 14:
        return 0.0
    recent = float(np.mean(values[-14:]))
    prior_slice = values[-28:-14] if values.size >= 28 else values[:-14]
    if prior_slice.size == 0:
        return 0.0
    prior = float(np.mean(prior_slice))
    if prior <= 1e-6:
        return 0.0 if recent <= 1e-6 else 100.0
    return round(((recent - prior) / prior) * 100.0, 2)


def derive_confidence(
    prep: PreparedSeries, residual_std: float, mean_demand: float, method: ForecastMethod
) -> ConfidenceLevel:
    """Derive qualitative forecast confidence from history depth, missingness, and noise."""
    if method == ForecastMethod.INSUFFICIENT_HISTORY or "HIGH_MISSING_DATA" in prep.flags:
        return ConfidenceLevel.LOW
    if method == ForecastMethod.EWMA or prep.observed_days < 28:
        return ConfidenceLevel.LOW
    cv = residual_std / max(mean_demand, 1e-3)
    if prep.observed_days >= 90 and prep.missing_days <= 5 and cv <= 0.60:
        return ConfidenceLevel.HIGH
    return ConfidenceLevel.MEDIUM


def insufficient_result(prep: PreparedSeries, config: DomainConfig) -> ForecastResult:
    """Return an explicit INSUFFICIENT_HISTORY result so risk maps to UNKNOWN."""
    zeros = tuple(0.0 for _ in range(config.analysis_horizon_days))
    return ForecastResult(
        facility_id=prep.facility_id,
        medicine_id=prep.medicine_id,
        method=ForecastMethod.INSUFFICIENT_HISTORY,
        horizon_days=config.analysis_horizon_days,
        daily_p10=zeros,
        daily_p50=zeros,
        daily_p90=zeros,
        mean_daily_demand=0.0,
        daily_residual_std=0.0,
        demand_trend_pct=0.0,
        observed_days=prep.observed_days,
        missing_days=prep.missing_days,
        confidence=ConfidenceLevel.LOW,
        data_quality_flags=prep.flags,
        bootstrap_paths=(),
    )


def bootstrap_from_residuals(
    point_forecast: NDArray[np.float64],
    residuals: NDArray[np.float64],
    rng: np.random.Generator,
    n_samples: int,
) -> NDArray[np.float64]:
    """Generate non-negative empirical residual bootstrap paths of shape (B, H)."""
    horizon = point_forecast.size
    window = residuals[-min(residuals.size, 90) :]
    centered = window - float(np.mean(window)) if window.size > 0 else np.zeros(1, dtype=np.float64)
    idx = rng.integers(0, centered.size, size=(n_samples, horizon))
    return np.maximum(0.0, point_forecast[None, :] + centered[idx])


def build_result_from_paths(inp: PathResultInput) -> ForecastResult:
    """Summarize bootstrap demand trajectories into P10/P50/P90 quantiles & diagnostics."""
    p10 = np.percentile(inp.paths, 10, axis=0)
    p50 = np.percentile(inp.paths, 50, axis=0)
    p90 = np.percentile(inp.paths, 90, axis=0)
    mean_demand = float(np.mean(inp.point_forecast))
    res_std = float(np.std(inp.residuals, ddof=1)) if inp.residuals.size > 1 else 0.0
    flags = tuple(dict.fromkeys((*inp.prep.flags, *inp.extra_flags)))
    confidence = derive_confidence(inp.prep, res_std, mean_demand, inp.method)
    return ForecastResult(
        facility_id=inp.prep.facility_id,
        medicine_id=inp.prep.medicine_id,
        method=inp.method,
        horizon_days=int(inp.point_forecast.size),
        daily_p10=tuple(round(float(x), 4) for x in p10),
        daily_p50=tuple(round(float(x), 4) for x in p50),
        daily_p90=tuple(round(float(x), 4) for x in p90),
        mean_daily_demand=round(mean_demand, 4),
        daily_residual_std=round(res_std, 4),
        demand_trend_pct=compute_trend_pct(inp.prep.imputed_values),
        observed_days=inp.prep.observed_days,
        missing_days=inp.prep.missing_days,
        confidence=confidence,
        data_quality_flags=flags,
        bootstrap_paths=tuple(tuple(float(v) for v in row) for row in inp.paths),
    )


def forecast_croston_sba(
    prep: PreparedSeries, rng: np.random.Generator, config: DomainConfig
) -> ForecastResult:
    """Croston with Syntetos-Boylan Approximation skipping NaN missing reporting days."""
    observed = prep.raw_with_nans[~np.isnan(prep.raw_with_nans)]
    alpha = config.croston_alpha
    nonzero_idx = np.flatnonzero(observed > 0.0)
    z = float(observed[nonzero_idx[0]])
    p = float(max(1, nonzero_idx[0] + 1))
    fitted = np.zeros(observed.size, dtype=np.float64)
    q = 1

    for t in range(observed.size):
        fitted[t] = (1.0 - alpha / 2.0) * (z / max(p, 1e-6))
        if observed[t] > 0.0:
            z = alpha * float(observed[t]) + (1.0 - alpha) * z
            p = alpha * float(q) + (1.0 - alpha) * p
            q = 1
        else:
            q += 1

    sba_rate = max(0.0, (1.0 - alpha / 2.0) * (z / max(p, 1e-6)))
    point_forecast = np.full(config.analysis_horizon_days, sba_rate, dtype=np.float64)
    residuals = observed - fitted

    obs_mean = float(np.mean(observed))
    scale = sba_rate / obs_mean if obs_mean > 1e-6 else 1.0
    sample_idx = rng.integers(
        0, observed.size, size=(config.bootstrap_samples, config.analysis_horizon_days)
    )
    paths = np.maximum(0.0, observed[sample_idx] * scale)
    return build_result_from_paths(
        PathResultInput(
            prep=prep,
            method=ForecastMethod.CROSTON_SBA,
            point_forecast=point_forecast,
            residuals=residuals,
            paths=paths,
        )
    )


def forecast_ewma(
    prep: PreparedSeries, rng: np.random.Generator, config: DomainConfig
) -> ForecastResult:
    """Short-history EWMA fallback with empirical residual bootstrap intervals."""
    vals = prep.imputed_values
    alpha = config.ewma_alpha
    level = float(vals[0])
    fitted = np.zeros(vals.size, dtype=np.float64)
    for t in range(vals.size):
        fitted[t] = level
        level = alpha * float(vals[t]) + (1.0 - alpha) * level

    point_forecast = np.full(config.analysis_horizon_days, max(0.0, level), dtype=np.float64)
    residuals = vals - fitted
    paths = bootstrap_from_residuals(point_forecast, residuals, rng, config.bootstrap_samples)
    return build_result_from_paths(
        PathResultInput(
            prep=prep,
            method=ForecastMethod.EWMA,
            point_forecast=point_forecast,
            residuals=residuals,
            paths=paths,
            extra_flags=("SHORT_HISTORY_EWMA",),
        )
    )
