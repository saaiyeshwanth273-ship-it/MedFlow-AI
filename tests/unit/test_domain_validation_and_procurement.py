"""Unit tests for domain input validation branches, missing-day flags, and procurement caps."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.domain.config import DEFAULT_DOMAIN_CONFIG
from app.domain.procurement import plan_procurement
from app.domain.types import (
    BatchInput,
    ConfidenceLevel,
    ConsumptionPoint,
    Criticality,
    FacilityInput,
    ForecastMethod,
    ForecastResult,
    LeadTimeInput,
    MedicineInput,
    RiskLevel,
    StockoutRiskResult,
)
from app.domain.validation import (
    DomainValidationError,
    prepare_daily_series,
    validate_network_inputs,
)

AS_OF = date(2026, 6, 30)


def _base_inputs() -> tuple[
    list[FacilityInput],
    list[MedicineInput],
    list[BatchInput],
    dict[tuple[int, int], list[ConsumptionPoint]],
    dict[tuple[int, int], LeadTimeInput],
]:
    facs = [FacilityInput(1, "F1", "Clinic", "PHC", 17.4, 78.4, 500, True, 100)]
    meds = [MedicineInput(1, "M1", "Med", "units", 10, 20, 180, False, 2.0, Criticality.ESSENTIAL)]
    batches = [
        BatchInput(1, "B1", 1, 1, 40, 0, AS_OF + timedelta(days=90), AS_OF - timedelta(days=10))
    ]
    cons = {(1, 1): [ConsumptionPoint(AS_OF - timedelta(days=1), 2.0)]}
    lts = {(1, 1): LeadTimeInput(1, 1, 7.0, 1.0, 0, None)}
    return facs, meds, batches, cons, lts


@pytest.mark.unit
@pytest.mark.parametrize(
    ("mutator_name", "expected_fragment"),
    [
        ("dup_facility", "Duplicate facility"),
        ("bad_fac_cap", "Facility capacity must be positive"),
        ("bad_fac_coords", "Invalid coordinates"),
        ("dup_medicine", "Duplicate medicine"),
        ("bad_med_spec", "Invalid medicine specification"),
        ("unknown_batch_ref", "references unknown entity"),
        ("dup_batch_code", "Duplicate batch code"),
        ("neg_batch_qty", "Negative batch quantity"),
        ("reserved_gt_on_hand", "Reserved exceeds on-hand"),
        ("impossible_batch_dates", "Impossible batch dates"),
        ("unknown_cons_pair", "Consumption references unknown pair"),
        ("dup_cons_date", "Duplicate consumption date"),
        ("future_cons_date", "Future consumption date"),
        ("neg_cons_value", "Invalid consumption value"),
        ("unknown_lt_pair", "Lead time references unknown pair"),
        ("invalid_lt_params", "Invalid lead-time parameters"),
    ],
)
def test_validate_network_inputs_rejects_every_structural_violation(
    mutator_name: str, expected_fragment: str
) -> None:
    """Every validation guard raises DomainValidationError with a specific message."""
    facs, meds, batches, cons, lts = _base_inputs()
    if mutator_name == "dup_facility":
        facs.append(FacilityInput(1, "F2", "Dup", "PHC", 17.5, 78.5, 500, True, 100))
    elif mutator_name == "bad_fac_cap":
        facs[0] = FacilityInput(1, "F1", "Clinic", "PHC", 17.4, 78.4, 0, True, 100)
    elif mutator_name == "bad_fac_coords":
        facs[0] = FacilityInput(1, "F1", "Clinic", "PHC", 95.0, 78.4, 500, True, 100)
    elif mutator_name == "dup_medicine":
        meds.append(
            MedicineInput(1, "M2", "Dup", "units", 10, 20, 180, False, 2.0, Criticality.ESSENTIAL)
        )
    elif mutator_name == "bad_med_spec":
        meds[0] = MedicineInput(1, "M1", "Med", "units", 0, 20, 180, False, 2.0, Criticality.VITAL)
    elif mutator_name == "unknown_batch_ref":
        batches[0] = BatchInput(
            1, "B1", 99, 1, 40, 0, AS_OF + timedelta(days=90), AS_OF - timedelta(days=10)
        )
    elif mutator_name == "dup_batch_code":
        batches.append(
            BatchInput(2, "B1", 1, 1, 10, 0, AS_OF + timedelta(days=90), AS_OF - timedelta(days=5))
        )
    elif mutator_name == "neg_batch_qty":
        batches[0] = BatchInput(
            1, "B1", 1, 1, -1, 0, AS_OF + timedelta(days=90), AS_OF - timedelta(days=10)
        )
    elif mutator_name == "reserved_gt_on_hand":
        batches[0] = BatchInput(
            1, "B1", 1, 1, 10, 15, AS_OF + timedelta(days=90), AS_OF - timedelta(days=10)
        )
    elif mutator_name == "impossible_batch_dates":
        batches[0] = BatchInput(
            1, "B1", 1, 1, 10, 0, AS_OF - timedelta(days=20), AS_OF - timedelta(days=10)
        )
    elif mutator_name == "unknown_cons_pair":
        cons[(99, 1)] = [ConsumptionPoint(AS_OF - timedelta(days=1), 1.0)]
    elif mutator_name == "dup_cons_date":
        cons[(1, 1)].append(ConsumptionPoint(AS_OF - timedelta(days=1), 3.0))
    elif mutator_name == "future_cons_date":
        cons[(1, 1)].append(ConsumptionPoint(AS_OF + timedelta(days=1), 1.0))
    elif mutator_name == "neg_cons_value":
        cons[(1, 1)].append(ConsumptionPoint(AS_OF - timedelta(days=2), -5.0))
    elif mutator_name == "unknown_lt_pair":
        lts[(99, 1)] = LeadTimeInput(99, 1, 5.0, 1.0, 0, None)
    elif mutator_name == "invalid_lt_params":
        lts[(1, 1)] = LeadTimeInput(1, 1, 0.0, 1.0, 0, None)

    with pytest.raises(DomainValidationError, match=expected_fragment):
        validate_network_inputs(
            facilities=facs,
            medicines=meds,
            batches=batches,
            consumption_by_pair=cons,
            lead_times=lts,
            as_of_date=AS_OF,
        )


@pytest.mark.unit
def test_prepare_daily_series_empty_and_high_missing_ratio_flags() -> None:
    """Empty series returns INSUFFICIENT_HISTORY; >30% missing days emits HIGH_MISSING_DATA."""
    empty = prepare_daily_series(facility_id=1, medicine_id=1, points=[], as_of_date=AS_OF)
    assert empty.observed_days == 0
    assert "INSUFFICIENT_HISTORY" in empty.flags

    # 10 observed days spread across a 40-day span -> 75% missing -> HIGH_MISSING_DATA
    sparse_points = [
        ConsumptionPoint(AS_OF - timedelta(days=offset), 4.0) for offset in range(0, 40, 4)
    ]
    sparse = prepare_daily_series(
        facility_id=1, medicine_id=1, points=sparse_points, as_of_date=AS_OF
    )
    assert sparse.missing_days > 0
    assert "MISSING_DAYS_IMPUTED" in sparse.flags
    assert "HIGH_MISSING_DATA" in sparse.flags


@pytest.mark.unit
def test_procurement_shelf_life_cap_and_zero_storage_suppression() -> None:
    """Short shelf life caps order quantity; zero storage space suppresses order cleanly."""
    fac = FacilityInput(1, "F1", "Clinic", "PHC", 17.0, 78.0, 500, True, 100)
    short_shelf_med = MedicineInput(
        1, "M1", "ShortShelf", "vials", 10, 40, 15, False, 5.0, Criticality.VITAL
    )
    h = DEFAULT_DOMAIN_CONFIG.analysis_horizon_days
    vals = tuple(1.0 for _ in range(h))
    fc = ForecastResult(
        1,
        1,
        ForecastMethod.HOLT_WINTERS_DAMPED,
        h,
        vals,
        vals,
        vals,
        1.0,
        0.2,
        0.0,
        180,
        0,
        ConfidenceLevel.HIGH,
        (),
        tuple(vals for _ in range(20)),
    )
    lt = LeadTimeInput(1, 1, 10.0, 2.0, 0, None)
    risk = StockoutRiskResult(
        1,
        1,
        2,
        0,
        5.0,
        2.0,
        2.0,
        3.0,
        False,
        False,
        False,
        h,
        "2.0 days",
        0.95,
        RiskLevel.CRITICAL,
        ForecastMethod.HOLT_WINTERS_DAMPED,
        ConfidenceLevel.HIGH,
        (),
        tuple(0.0 for _ in range(h)),
    )

    # Shelf cap = floor(1.0 * 15 * 0.70) = 10 -> MOQ 40 is capped down to 10 (shelf-life cap!)
    recs = plan_procurement(
        facilities={1: fac},
        medicines={1: short_shelf_med},
        forecasts={(1, 1): fc},
        risks={(1, 1): risk},
        lead_times={(1, 1): lt},
        approved_inbound_by_pair={},
        storage_used_by_facility={1: 0},
        as_of_date=AS_OF,
    )
    assert len(recs) == 1
    assert recs[0].capped_by_shelf_life is True
    assert recs[0].recommended_quantity == 10
    assert "shelf-life consumability" in recs[0].reason.lower()

    # Remaining storage below pack_size (5 < 10) exercises _floor_to_pack sub-pack branch
    recs_tight = plan_procurement(
        facilities={1: fac},
        medicines={1: short_shelf_med},
        forecasts={(1, 1): fc},
        risks={(1, 1): risk},
        lead_times={(1, 1): lt},
        approved_inbound_by_pair={},
        storage_used_by_facility={1: 495},
        as_of_date=AS_OF,
    )
    assert len(recs_tight) == 1
    assert recs_tight[0].recommended_quantity == 5
    assert recs_tight[0].capped_by_storage is True

    # Zero remaining storage yields qty=0 -> suppressed cleanly (no empty order proposed)
    recs_full = plan_procurement(
        facilities={1: fac},
        medicines={1: short_shelf_med},
        forecasts={(1, 1): fc},
        risks={(1, 1): risk},
        lead_times={(1, 1): lt},
        approved_inbound_by_pair={},
        storage_used_by_facility={1: 500},
        as_of_date=AS_OF,
    )
    assert recs_full == []
