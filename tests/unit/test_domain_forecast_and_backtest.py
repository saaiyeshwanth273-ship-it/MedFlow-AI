"""Unit tests for forecasting, holdout backtest vs naive, interval coverage, & validation."""

from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np
import pytest

from app.domain.config import DEFAULT_DOMAIN_CONFIG
from app.domain.depletion import evaluate_stockout_risk
from app.domain.forecasting import forecast_all_series
from app.domain.types import (
    BatchInput,
    ConfidenceLevel,
    ConsumptionPoint,
    Criticality,
    FacilityInput,
    ForecastMethod,
    LeadTimeInput,
    MedicineInput,
    RiskLevel,
)
from app.domain.validation import (
    DomainValidationError,
    prepare_daily_series,
    validate_network_inputs,
)

AS_OF = date(2026, 6, 30)


def _synthetic_seasonal_series(
    n_days: int, seed: int, slope: float = 0.015, noise_std: float = 0.4
) -> list[ConsumptionPoint]:
    rng = np.random.default_rng(seed)
    weekly = [4.0, 3.0, 1.5, 0.5, 2.0, -4.5, -6.5]
    pts: list[ConsumptionPoint] = []
    for i in range(n_days):
        day = AS_OF - timedelta(days=n_days - 1 - i)
        val = max(0.5, 16.0 + slope * i + weekly[day.weekday()] + float(rng.normal(0.0, noise_std)))
        pts.append(ConsumptionPoint(consumption_date=day, quantity_consumed=round(val, 2)))
    return pts


@pytest.mark.unit
def test_holt_winters_backtest_beats_naive_baselines() -> None:
    """Damped Holt-Winters must beat naive last-value & 7-day moving average on seasonal holdout."""
    full_series = _synthetic_seasonal_series(n_days=140, seed=7, slope=0.02, noise_std=0.35)
    train_pts = full_series[:112]
    holdout_pts = full_series[112:]  # 28-day out-of-sample holdout
    train_as_of = train_pts[-1].consumption_date

    fc_map = forecast_all_series(
        pairs=[(1, 1)],
        consumption_by_pair={(1, 1): train_pts},
        as_of_date=train_as_of,
        rng=np.random.default_rng(101),
    )
    fc = fc_map[(1, 1)]
    assert fc.method == ForecastMethod.HOLT_WINTERS_DAMPED

    y_true = np.array([p.quantity_consumed for p in holdout_pts], dtype=np.float64)
    y_hw = np.array(fc.daily_p50[: len(holdout_pts)], dtype=np.float64)
    y_naive_last = np.full_like(y_true, train_pts[-1].quantity_consumed)
    y_naive_ma7 = np.full_like(
        y_true, float(np.mean([p.quantity_consumed for p in train_pts[-7:]]))
    )

    mae_hw = float(np.mean(np.abs(y_true - y_hw)))
    mae_last = float(np.mean(np.abs(y_true - y_naive_last)))
    mae_ma7 = float(np.mean(np.abs(y_true - y_naive_ma7)))
    rmse_hw = float(np.sqrt(np.mean((y_true - y_hw) ** 2)))
    rmse_ma7 = float(np.sqrt(np.mean((y_true - y_naive_ma7) ** 2)))

    assert mae_hw < mae_last * 0.5
    assert mae_hw < mae_ma7 * 0.5
    assert rmse_hw < rmse_ma7 * 0.5


@pytest.mark.unit
def test_bootstrap_prediction_interval_empirical_coverage() -> None:
    """P10-P90 (80% nominal) intervals must exhibit realistic out-of-sample empirical coverage."""
    covered = 0
    total = 0
    for trial_seed in range(12):
        full = _synthetic_seasonal_series(
            n_days=120, seed=500 + trial_seed, slope=0.0, noise_std=1.2
        )
        train_pts = full[:100]
        holdout = full[100:]
        fc = forecast_all_series(
            pairs=[(1, 1)],
            consumption_by_pair={(1, 1): train_pts},
            as_of_date=train_pts[-1].consumption_date,
            rng=np.random.default_rng(200 + trial_seed),
        )[(1, 1)]
        for h_idx, pt in enumerate(holdout):
            if fc.daily_p10[h_idx] <= pt.quantity_consumed <= fc.daily_p90[h_idx]:
                covered += 1
            total += 1

    coverage = covered / total
    assert 0.65 <= coverage <= 0.95, f"Unexpected P10-P90 empirical coverage: {coverage:.3f}"


@pytest.mark.unit
def test_croston_sba_intermittent_skips_missing_days() -> None:
    """Intermittent series select Croston-SBA and skip unreported missing days safely."""
    pts: list[ConsumptionPoint] = []
    for i in range(90):
        day = AS_OF - timedelta(days=89 - i)
        if i in (20, 40, 60):  # missing reporting days
            continue
        qty = 6.0 if i % 6 == 0 else 0.0
        pts.append(ConsumptionPoint(consumption_date=day, quantity_consumed=qty))

    fc = forecast_all_series(
        pairs=[(1, 2)],
        consumption_by_pair={(1, 2): pts},
        as_of_date=AS_OF,
        rng=np.random.default_rng(42),
    )[(1, 2)]
    assert fc.method == ForecastMethod.CROSTON_SBA
    assert "INTERMITTENT_DEMAND" in fc.data_quality_flags
    assert "MISSING_DAYS_SKIPPED_INTERMITTENT" in fc.data_quality_flags
    # True average is ~1.0 unit/day (6 units every 6 days); SBA should be close.
    assert 0.65 <= fc.mean_daily_demand <= 1.35


@pytest.mark.unit
def test_ewma_short_history_and_insufficient_history_unknown_risk() -> None:
    """14-day continuous history uses EWMA; <7 days yields UNKNOWN risk (CRITICAL if stock=0)."""
    short_14 = [
        ConsumptionPoint(consumption_date=AS_OF - timedelta(days=13 - i), quantity_consumed=4.0)
        for i in range(14)
    ]
    short_4 = [
        ConsumptionPoint(consumption_date=AS_OF - timedelta(days=3 - i), quantity_consumed=4.0)
        for i in range(4)
    ]
    fc_map = forecast_all_series(
        pairs=[(1, 1), (1, 2)],
        consumption_by_pair={(1, 1): short_14, (1, 2): short_4},
        as_of_date=AS_OF,
        rng=np.random.default_rng(42),
    )
    assert fc_map[(1, 1)].method == ForecastMethod.EWMA
    assert "SHORT_HISTORY_EWMA" in fc_map[(1, 1)].data_quality_flags
    assert fc_map[(1, 1)].confidence == ConfidenceLevel.LOW

    assert fc_map[(1, 2)].method == ForecastMethod.INSUFFICIENT_HISTORY
    assert "INSUFFICIENT_HISTORY" in fc_map[(1, 2)].data_quality_flags

    med = MedicineInput(1, "M1", "Drug", "units", 5, 10, 180, False, 1.0, Criticality.ESSENTIAL)
    lt = LeadTimeInput(1, 2, 7.0, 1.0, 0, None)
    healthy_batch = [
        BatchInput(1, "B1", 1, 2, 50, 0, AS_OF + timedelta(days=90), AS_OF - timedelta(days=5))
    ]
    risk_unknown = evaluate_stockout_risk(
        forecast=fc_map[(1, 2)],
        batches=healthy_batch,
        lead_time=lt,
        medicine=med,
        as_of_date=AS_OF,
        rng=np.random.default_rng(1),
    )
    assert risk_unknown.risk_level == RiskLevel.UNKNOWN
    assert risk_unknown.stockout_probability is None

    risk_zero = evaluate_stockout_risk(
        forecast=fc_map[(1, 2)],
        batches=[],
        lead_time=lt,
        medicine=med,
        as_of_date=AS_OF,
        rng=np.random.default_rng(1),
    )
    assert risk_zero.risk_level == RiskLevel.CRITICAL


@pytest.mark.unit
def test_missing_days_same_weekday_imputation_and_censored_horizon() -> None:
    """Continuous missing days use same-weekday median; abundant stock reports right-censored."""
    pts: list[ConsumptionPoint] = []
    for i in range(60):
        day = AS_OF - timedelta(days=59 - i)
        if i == 25:  # drop one interior day
            continue
        val = 10.0 if day.weekday() == 0 else 2.0
        pts.append(ConsumptionPoint(consumption_date=day, quantity_consumed=val))

    prep = prepare_daily_series(facility_id=1, medicine_id=1, points=pts, as_of_date=AS_OF)
    assert prep.missing_days == 1
    assert "MISSING_DAYS_IMPUTED" in prep.flags
    dropped_wd = (AS_OF - timedelta(days=59 - 25)).weekday()
    expected_val = 10.0 if dropped_wd == 0 else 2.0
    assert math.isclose(float(prep.imputed_values[25]), expected_val, abs_tol=1e-6)

    fc = forecast_all_series(
        pairs=[(1, 1)],
        consumption_by_pair={(1, 1): pts},
        as_of_date=AS_OF,
        rng=np.random.default_rng(9),
    )[(1, 1)]
    med = MedicineInput(1, "M1", "Drug", "units", 5, 10, 365, False, 1.0, Criticality.ESSENTIAL)
    lt = LeadTimeInput(1, 1, 7.0, 1.0, 0, None)
    huge_batch = [
        BatchInput(1, "B1", 1, 1, 5000, 0, AS_OF + timedelta(days=300), AS_OF - timedelta(days=10))
    ]
    risk = evaluate_stockout_risk(
        forecast=fc,
        batches=huge_batch,
        lead_time=lt,
        medicine=med,
        as_of_date=AS_OF,
        rng=np.random.default_rng(9),
        config=DEFAULT_DOMAIN_CONFIG,
    )
    assert risk.censored_p50 is True
    assert risk.days_to_stockout_p50 is None
    assert "No stockout within 60-day horizon" in risk.days_to_stockout_label
    assert risk.risk_level == RiskLevel.LOW


@pytest.mark.unit
def test_validation_rejects_negatives_duplicates_impossible_dates_unknown_ids() -> None:
    """Domain validation rejects corrupt or inconsistent datasets upfront."""
    fac = FacilityInput(1, "F1", "Clinic", "PHC", 17.0, 78.0, 1000, True, 100)
    med = MedicineInput(1, "M1", "Med", "units", 5, 10, 180, False, 1.0, Criticality.VITAL)
    lt = {(1, 1): LeadTimeInput(1, 1, 5.0, 1.0, 0, None)}
    good_batch = BatchInput(1, "B1", 1, 1, 10, 0, AS_OF + timedelta(days=30), AS_OF)

    # Duplicate facility
    with pytest.raises(DomainValidationError, match="Duplicate facility"):
        validate_network_inputs(
            facilities=[fac, fac],
            medicines=[med],
            batches=[good_batch],
            consumption_by_pair={},
            lead_times=lt,
            as_of_date=AS_OF,
        )

    # Impossible batch date (expiry < received)
    bad_date = BatchInput(1, "B1", 1, 1, 10, 0, AS_OF - timedelta(days=10), AS_OF)
    with pytest.raises(DomainValidationError, match="Impossible batch dates"):
        validate_network_inputs(
            facilities=[fac],
            medicines=[med],
            batches=[bad_date],
            consumption_by_pair={},
            lead_times=lt,
            as_of_date=AS_OF,
        )

    # Unknown facility ID in batch
    unknown_ref = BatchInput(1, "B1", 99, 1, 10, 0, AS_OF + timedelta(days=10), AS_OF)
    with pytest.raises(DomainValidationError, match="unknown entity"):
        validate_network_inputs(
            facilities=[fac],
            medicines=[med],
            batches=[unknown_ref],
            consumption_by_pair={},
            lead_times=lt,
            as_of_date=AS_OF,
        )

    # Negative consumption
    neg_cons = {(1, 1): [ConsumptionPoint(consumption_date=AS_OF, quantity_consumed=-2.0)]}
    with pytest.raises(DomainValidationError, match="Invalid consumption"):
        validate_network_inputs(
            facilities=[fac],
            medicines=[med],
            batches=[good_batch],
            consumption_by_pair=neg_cons,
            lead_times=lt,
            as_of_date=AS_OF,
        )

    # Future consumption date past as_of_date
    future_cons = {
        (1, 1): [
            ConsumptionPoint(consumption_date=AS_OF + timedelta(days=1), quantity_consumed=2.0)
        ]
    }
    with pytest.raises(DomainValidationError, match="Future consumption"):
        validate_network_inputs(
            facilities=[fac],
            medicines=[med],
            batches=[good_batch],
            consumption_by_pair=future_cons,
            lead_times=lt,
            as_of_date=AS_OF,
        )
