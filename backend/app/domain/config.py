"""Central typed configuration for all domain forecasting, risk, and optimization thresholds."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DomainConfig:
    """Single source of truth for analytical horizons, thresholds, and weights."""

    # Unified analytical horizons
    analysis_horizon_days: int = 60
    expiry_horizon_days: int = 180
    redistribution_horizon_days: int = 14
    history_lookback_days: int = 180

    # History sufficiency and missing-day thresholds
    min_history_days: int = 7
    seasonal_min_history_days: int = 28
    intermittent_min_history_days: int = 14
    intermittent_zero_ratio: float = 0.40
    intermittent_min_nonzero_days: int = 4
    high_missing_ratio_threshold: float = 0.30

    # Forecasting parameters
    season_period_days: int = 7
    croston_alpha: float = 0.15
    ewma_alpha: float = 0.30
    bootstrap_samples: int = 500
    mc_trials: int = 1000

    # Single unified safety-stock service levels (used identically in redistribution & procurement)
    z_service_default: float = 1.645  # 95% one-sided normal quantile
    z_service_vital: float = 2.054  # 98% one-sided normal quantile for VITAL medicines

    # Configurable stockout risk thresholds
    risk_critical_prob: float = 0.70
    risk_critical_days: float = 5.0
    risk_high_prob: float = 0.40
    risk_high_days: float = 10.0
    risk_medium_prob: float = 0.15
    risk_medium_days: float = 20.0

    # Redistribution constraints and scoring weights
    dispatch_buffer_days: float = 0.5
    min_transfer_shelf_life_days: int = 14
    max_transfer_distance_km: float = 150.0
    assumed_road_speed_kmh: float = 40.0
    road_distance_factor: float = 1.3
    transfer_cost_per_km: float = 0.85
    transfer_handling_cost_per_unit: float = 0.10
    proposal_max_ttl_days: int = 7
    score_weight_expiry: float = 0.45
    score_weight_risk: float = 0.40
    score_weight_distance: float = 0.15

    # Expiry & procurement thresholds
    expiry_prioritise_days: int = 45
    expiry_imminent_disposal_days: int = 7
    procurement_review_period_days: int = 30
    procurement_shelf_life_utilization: float = 0.85


DEFAULT_DOMAIN_CONFIG = DomainConfig()
