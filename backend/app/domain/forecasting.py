"""Batch-vectorised damped Holt-Winters forecaster and adaptive model router."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date

import numpy as np
from numpy.typing import NDArray

from app.domain.config import DEFAULT_DOMAIN_CONFIG, DomainConfig
from app.domain.forecast_models import (
    PathResultInput,
    bootstrap_from_residuals,
    build_result_from_paths,
    forecast_croston_sba,
    forecast_ewma,
    insufficient_result,
)
from app.domain.types import ConsumptionPoint, ForecastMethod, ForecastResult
from app.domain.validation import PreparedSeries, prepare_daily_series

# 24-point bounded parameter grid for vectorised damped-trend additive Holt-Winters.
_HW_GRID: tuple[tuple[float, float, float, float], ...] = tuple(
    (alpha, beta, gamma, phi)
    for alpha in (0.15, 0.30, 0.50)
    for beta in (0.05, 0.15)
    for gamma in (0.10, 0.25)
    for phi in (0.85, 0.95)
)
_ALPHA_VEC = np.array([g[0] for g in _HW_GRID], dtype=np.float64)[None, :]
_BETA_VEC = np.array([g[1] for g in _HW_GRID], dtype=np.float64)[None, :]
_GAMMA_VEC = np.array([g[2] for g in _HW_GRID], dtype=np.float64)[None, :]
_PHI_VEC = np.array([g[3] for g in _HW_GRID], dtype=np.float64)[None, :]


@dataclass(frozen=True)
class _HwInitState:
    y_mat: NDArray[np.float64]
    l_init: NDArray[np.float64]
    b_init: NDArray[np.float64]
    s_init: NDArray[np.float64]
    best_idx: NDArray[np.intp]


def forecast_all_series(
    *,
    pairs: list[tuple[int, int]],
    consumption_by_pair: dict[tuple[int, int], list[ConsumptionPoint]],
    as_of_date: date,
    rng: np.random.Generator,
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG,
) -> dict[tuple[int, int], ForecastResult]:
    """Forecast all facility-medicine series, batch-vectorising Holt-Winters by length."""
    seasonal_groups: dict[int, list[PreparedSeries]] = defaultdict(list)
    results: dict[tuple[int, int], ForecastResult] = {}
    for pair in pairs:
        prep = prepare_daily_series(
            facility_id=pair[0],
            medicine_id=pair[1],
            points=consumption_by_pair.get(pair, []),
            as_of_date=as_of_date,
            config=config,
        )
        if prep.observed_days < config.min_history_days:
            results[pair] = insufficient_result(prep, config)
        elif (
            prep.observed_days >= config.intermittent_min_history_days
            and prep.zero_ratio >= config.intermittent_zero_ratio
            and prep.nonzero_days >= config.intermittent_min_nonzero_days
        ):
            results[pair] = forecast_croston_sba(prep, rng, config)
        elif (
            prep.imputed_values.size >= config.seasonal_min_history_days
            and prep.zero_ratio < config.intermittent_zero_ratio
        ):
            seasonal_groups[int(prep.imputed_values.size)].append(prep)
        else:
            results[pair] = forecast_ewma(prep, rng, config)
    for group in seasonal_groups.values():
        for item in _forecast_holt_winters_batch(group, rng, config):
            results[(item.facility_id, item.medicine_id)] = item
    return results


def _forecast_holt_winters_batch(
    group: list[PreparedSeries],
    rng: np.random.Generator,
    config: DomainConfig,
) -> list[ForecastResult]:
    """Fit damped-trend additive Holt-Winters across all equal-length series simultaneously."""
    y_mat = np.stack([p.imputed_values for p in group], axis=0)
    n_series, t_len = y_mat.shape
    m, n_grid = config.season_period_days, len(_HW_GRID)
    l_init = np.mean(y_mat[:, :m], axis=1)
    b_init = np.clip((np.mean(y_mat[:, m : 2 * m], axis=1) - l_init) / float(m), -5.0, 5.0)
    s_init = y_mat[:, :m] - l_init[:, None]
    level = np.broadcast_to(l_init[:, None], (n_series, n_grid)).copy()
    trend = np.broadcast_to(b_init[:, None], (n_series, n_grid)).copy()
    season = np.broadcast_to(s_init[:, None, :], (n_series, n_grid, m)).copy()
    sse = np.zeros((n_series, n_grid), dtype=np.float64)
    for t in range(t_len):
        s_idx = t % m
        s_cur = season[:, :, s_idx]
        err = y_mat[:, t : t + 1] - (level + _PHI_VEC * trend + s_cur)
        sse += err * err
        new_level = _ALPHA_VEC * (y_mat[:, t : t + 1] - s_cur) + (1.0 - _ALPHA_VEC) * (
            level + _PHI_VEC * trend
        )
        new_trend = _BETA_VEC * (new_level - level) + (1.0 - _BETA_VEC) * _PHI_VEC * trend
        season[:, :, s_idx] = (
            _GAMMA_VEC * (y_mat[:, t : t + 1] - new_level) + (1.0 - _GAMMA_VEC) * s_cur
        )
        level, trend = new_level, new_trend
    hw_state = _HwInitState(y_mat, l_init, b_init, s_init, np.argmin(sse, axis=1))
    return _project_best_hw(group, hw_state, rng, config)


def _refit_selected_hw(
    hw_state: _HwInitState,
    period: int,
) -> tuple[
    NDArray[np.float64],
    NDArray[np.float64],
    NDArray[np.float64],
    NDArray[np.float64],
    NDArray[np.float64],
]:
    y_mat = hw_state.y_mat
    n_series, t_len = y_mat.shape
    alpha = np.array([_HW_GRID[int(i)][0] for i in hw_state.best_idx], dtype=np.float64)
    beta = np.array([_HW_GRID[int(i)][1] for i in hw_state.best_idx], dtype=np.float64)
    gamma = np.array([_HW_GRID[int(i)][2] for i in hw_state.best_idx], dtype=np.float64)
    phi = np.array([_HW_GRID[int(i)][3] for i in hw_state.best_idx], dtype=np.float64)
    level = hw_state.l_init.copy()
    trend = hw_state.b_init.copy()
    season = hw_state.s_init.copy()
    residuals = np.zeros((n_series, t_len), dtype=np.float64)
    for t in range(t_len):
        s_idx = t % period
        s_cur = season[:, s_idx]
        residuals[:, t] = y_mat[:, t] - (level + phi * trend + s_cur)
        new_level = alpha * (y_mat[:, t] - s_cur) + (1.0 - alpha) * (level + phi * trend)
        new_trend = beta * (new_level - level) + (1.0 - beta) * phi * trend
        season[:, s_idx] = gamma * (y_mat[:, t] - new_level) + (1.0 - gamma) * s_cur
        level, trend = new_level, new_trend
    return level, trend, season, phi, residuals


def _project_best_hw(
    group: list[PreparedSeries],
    hw_state: _HwInitState,
    rng: np.random.Generator,
    config: DomainConfig,
) -> list[ForecastResult]:
    t_len = hw_state.y_mat.shape[1]
    m, horizon = config.season_period_days, config.analysis_horizon_days
    level, trend, season, phi, residuals = _refit_selected_hw(hw_state, m)
    steps = np.arange(1, horizon + 1, dtype=np.float64)[None, :]
    phi_col = phi[:, None]
    damped_sum = phi_col * (1.0 - np.power(phi_col, steps)) / (1.0 - phi_col)
    season_idx = (t_len + np.arange(horizon)) % m
    point_mat = np.maximum(
        0.0, level[:, None] + trend[:, None] * damped_sum + season[:, season_idx]
    )
    return [
        build_result_from_paths(
            PathResultInput(
                prep=prep,
                method=ForecastMethod.HOLT_WINTERS_DAMPED,
                point_forecast=point_mat[idx],
                residuals=residuals[idx],
                paths=bootstrap_from_residuals(
                    point_mat[idx], residuals[idx], rng, config.bootstrap_samples
                ),
            )
        )
        for idx, prep in enumerate(group)
    ]
