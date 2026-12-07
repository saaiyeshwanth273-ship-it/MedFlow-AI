"""Unit tests for FEFO depletion, expiry, redistribution constraints, procurement, and KPIs."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest

from app.domain.config import DEFAULT_DOMAIN_CONFIG
from app.domain.depletion import (
    classify_stockout_risk,
    compute_safety_stock,
    evaluate_stockout_risk,
)
from app.domain.expiry import evaluate_batch_expiry
from app.domain.explainer import build_transfer_evidence
from app.domain.pipeline import PersistedTransferSummary, run_network_pipeline
from app.domain.procurement import plan_procurement
from app.domain.redistribution import TransferCheckContext, validate_transfer_constraints
from app.domain.simulator import generate_demo_scenario
from app.domain.types import (
    BatchInput,
    ConfidenceLevel,
    Criticality,
    ExpiryAction,
    FacilityInput,
    ForecastMethod,
    ForecastResult,
    LeadTimeInput,
    MedicineInput,
    RiskLevel,
    StockoutRiskResult,
)

AS_OF = date(2026, 6, 30)


def _const_forecast(fid: int, mid: int, rate: float, std: float = 0.2) -> ForecastResult:
    h = DEFAULT_DOMAIN_CONFIG.analysis_horizon_days
    vals = tuple(rate for _ in range(h))
    paths = tuple(vals for _ in range(50))
    return ForecastResult(
        facility_id=fid,
        medicine_id=mid,
        method=ForecastMethod.HOLT_WINTERS_DAMPED,
        horizon_days=h,
        daily_p10=vals,
        daily_p50=vals,
        daily_p90=vals,
        mean_daily_demand=rate,
        daily_residual_std=std,
        demand_trend_pct=5.0,
        observed_days=180,
        missing_days=0,
        confidence=ConfidenceLevel.HIGH,
        data_quality_flags=(),
        bootstrap_paths=paths,
    )


@pytest.mark.unit
def test_fefo_excludes_expired_and_drops_mid_horizon_expiries() -> None:
    """Expired stock is never counted; batches expiring mid-horizon drop before later dispensing."""
    med = MedicineInput(1, "M1", "Med", "units", 5, 10, 180, False, 2.0, Criticality.ESSENTIAL)
    lt = LeadTimeInput(1, 1, 10.0, 0.0, 0, None)
    fc = _const_forecast(1, 1, rate=2.0, std=0.0)
    batches = [
        # Already expired: MUST be excluded
        BatchInput(1, "EXP", 1, 1, 500, 0, AS_OF - timedelta(days=1), AS_OF - timedelta(days=90)),
        # Expiring in 3 days with 100 units: at 2/day only 6 consumed, remaining 94 expire on day 4!
        BatchInput(2, "NEAR", 1, 1, 100, 0, AS_OF + timedelta(days=3), AS_OF - timedelta(days=30)),
    ]
    risk = evaluate_stockout_risk(
        forecast=fc,
        batches=batches,
        lead_time=lt,
        medicine=med,
        as_of_date=AS_OF,
        rng=np.random.default_rng(1),
    )
    assert risk.expired_stock_excluded == 500
    assert risk.usable_stock == 100
    # After day 3 expires, day 4 hits stockout even though 94 units were left!
    assert risk.days_to_stockout_p50 is not None
    assert 3.0 <= risk.days_to_stockout_p50 <= 4.0
    assert risk.risk_level == RiskLevel.CRITICAL


@pytest.mark.unit
def test_expiry_intelligence_math_and_actions() -> None:
    """Verify FEFO consumption per batch, units/cost at risk, and action classification."""
    med = MedicineInput(1, "M1", "Med", "units", 5, 10, 180, False, 3.5, Criticality.ESSENTIAL)
    fc = _const_forecast(1, 1, rate=1.0, std=0.0)
    batches = [
        BatchInput(1, "ALREADY-EXP", 1, 1, 10, 0, AS_OF, AS_OF - timedelta(days=60)),
        BatchInput(
            2, "IMMINENT", 1, 1, 20, 0, AS_OF + timedelta(days=5), AS_OF - timedelta(days=60)
        ),
        BatchInput(
            3, "REDIST", 1, 1, 50, 0, AS_OF + timedelta(days=25), AS_OF - timedelta(days=40)
        ),
        BatchInput(
            4, "REDUCE", 1, 1, 80, 0, AS_OF + timedelta(days=60), AS_OF - timedelta(days=10)
        ),
    ]
    res = {
        r.batch_code: r
        for r in evaluate_batch_expiry(
            batches=batches, forecast=fc, medicine=med, as_of_date=AS_OF, donor_has_surplus=True
        )
    }
    assert res["ALREADY-EXP"].recommended_action == ExpiryAction.FLAG_FOR_DISPOSAL
    assert res["ALREADY-EXP"].units_at_risk == 10
    assert res["ALREADY-EXP"].cost_at_risk == 35.0

    # Days 1..5 consume 5 of IMMINENT -> 15 at risk, < 7 days -> FLAG_FOR_DISPOSAL
    assert res["IMMINENT"].units_at_risk == 15
    assert res["IMMINENT"].recommended_action == ExpiryAction.FLAG_FOR_DISPOSAL

    # Days 6..25 consume 20 of REDIST -> 30 at risk, surplus & >=15d -> REDISTRIBUTE
    assert res["REDIST"].units_at_risk == 30
    assert res["REDIST"].recommended_action == ExpiryAction.REDISTRIBUTE

    # Days 26..60 consume 35 of REDUCE -> 45 at risk, >45d without surplus => REDUCE_NEXT_ORDER
    res_no_surplus = {
        r.batch_code: r
        for r in evaluate_batch_expiry(
            batches=[batches[3]],
            forecast=fc,
            medicine=med,
            as_of_date=AS_OF,
            donor_has_surplus=False,
        )
    }
    assert res_no_surplus["REDUCE"].recommended_action == ExpiryAction.REDUCE_NEXT_ORDER


@pytest.mark.unit
def test_risk_classification_thresholds() -> None:
    """Verify exact configurable CRITICAL/HIGH/MEDIUM/LOW/UNKNOWN threshold boundaries."""
    assert (
        classify_stockout_risk(
            stockout_probability=0.70,
            days_to_stockout_p50=30.0,
            usable_stock=50,
            has_sufficient_history=True,
        )
        == RiskLevel.CRITICAL
    )
    assert (
        classify_stockout_risk(
            stockout_probability=0.10,
            days_to_stockout_p50=5.0,
            usable_stock=50,
            has_sufficient_history=True,
        )
        == RiskLevel.CRITICAL
    )
    assert (
        classify_stockout_risk(
            stockout_probability=0.40,
            days_to_stockout_p50=25.0,
            usable_stock=50,
            has_sufficient_history=True,
        )
        == RiskLevel.HIGH
    )
    assert (
        classify_stockout_risk(
            stockout_probability=0.15,
            days_to_stockout_p50=25.0,
            usable_stock=50,
            has_sufficient_history=True,
        )
        == RiskLevel.MEDIUM
    )
    assert (
        classify_stockout_risk(
            stockout_probability=0.05,
            days_to_stockout_p50=None,
            usable_stock=50,
            has_sufficient_history=True,
        )
        == RiskLevel.LOW
    )
    assert (
        classify_stockout_risk(
            stockout_probability=None,
            days_to_stockout_p50=None,
            usable_stock=50,
            has_sufficient_history=False,
        )
        == RiskLevel.UNKNOWN
    )


@pytest.mark.unit
def test_every_redistribution_hard_constraint_enforced() -> None:
    """Test valid transfer plus explicit failure code for every hard redistribution constraint."""
    donor = FacilityInput(1, "D1", "Donor", "DISTRICT_HOSPITAL", 17.4, 78.4, 1000, True, 50)
    receiver = FacilityInput(2, "R1", "Receiver", "PHC", 17.45, 78.45, 200, True, 50)
    med = MedicineInput(1, "M1", "Vaccine", "vials", 5, 10, 180, True, 10.0, Criticality.VITAL)
    batch = BatchInput(
        10, "B10", 1, 1, 80, 0, AS_OF + timedelta(days=40), AS_OF - timedelta(days=10)
    )
    rec_fc = _const_forecast(2, 1, rate=2.0)
    rec_risk = StockoutRiskResult(
        facility_id=2,
        medicine_id=1,
        usable_stock=6,
        expired_stock_excluded=0,
        safety_stock=5.0,
        days_to_stockout_p10=3.0,
        days_to_stockout_p50=3.5,
        days_to_stockout_p90=4.0,
        censored_p10=False,
        censored_p50=False,
        censored_p90=False,
        horizon_days=60,
        days_to_stockout_label="3.5 days",
        stockout_probability=0.95,
        risk_level=RiskLevel.CRITICAL,
        forecast_method=ForecastMethod.HOLT_WINTERS_DAMPED,
        confidence=ConfidenceLevel.HIGH,
        data_quality_flags=(),
        projected_usable_stock_p50=tuple(0.0 for _ in range(60)),
    )

    def _ctx(
        *,
        receiver_override: FacilityInput = receiver,
        donor_batch: BatchInput = batch,
        donor_remaining_vehicle_capacity: int = 50,
        receiver_total_storage_used: int = 20,
        receiver_forecast: ForecastResult = rec_fc,
        distance_km: float = 30.0,
        transit_hours: float = 1.0,
        quantity: int = 25,
        expires_on_date: date = AS_OF + timedelta(days=2),
    ) -> TransferCheckContext:
        return TransferCheckContext(
            donor=donor,
            receiver=receiver_override,
            medicine=med,
            donor_batch=donor_batch,
            donor_batch_available_qty=80,
            donor_usable_stock=80,
            donor_safety_stock=20.0,
            donor_remaining_vehicle_capacity=donor_remaining_vehicle_capacity,
            receiver_existing_batches=[],
            receiver_total_storage_used=receiver_total_storage_used,
            receiver_forecast=receiver_forecast,
            receiver_risk=rec_risk,
            distance_km=distance_km,
            transit_hours=transit_hours,
            quantity=quantity,
            as_of_date=AS_OF,
            expires_on_date=expires_on_date,
        )

    assert validate_transfer_constraints(_ctx()) == []
    assert "DONOR_BELOW_SAFETY_STOCK" in validate_transfer_constraints(_ctx(quantity=65))
    # P10 is 3.0d; transit 62h (2.58d) + 0.5d dispatch buffer = 3.08d >= 3.0d -> fails!
    assert "TRANSIT_EXCEEDS_P10_STOCKOUT" in validate_transfer_constraints(_ctx(transit_hours=62.0))
    short_batch = BatchInput(
        10, "B10", 1, 1, 80, 0, AS_OF + timedelta(days=10), AS_OF - timedelta(days=20)
    )
    assert "INSUFFICIENT_REMAINING_SHELF_LIFE" in validate_transfer_constraints(
        _ctx(donor_batch=short_batch)
    )
    # Slow receiver (0.2/day) cannot consume 25 units within 39 days before expiry (39*0.2 = 7.8)
    assert "RECEIVER_CANNOT_CONSUME_BEFORE_EXPIRY" in validate_transfer_constraints(
        _ctx(receiver_forecast=_const_forecast(2, 1, rate=0.2))
    )
    assert "EXCEEDS_VEHICLE_CAPACITY" in validate_transfer_constraints(
        _ctx(donor_remaining_vehicle_capacity=10)
    )
    assert "EXCEEDS_MAX_DISTANCE" in validate_transfer_constraints(_ctx(distance_km=200.0))
    no_cold = FacilityInput(2, "R1", "Receiver", "PHC", 17.45, 78.45, 200, False, 50)
    assert "COLD_CHAIN_INCOMPATIBLE" in validate_transfer_constraints(
        _ctx(receiver_override=no_cold)
    )
    assert "PROPOSAL_EXPIRED" in validate_transfer_constraints(
        _ctx(expires_on_date=AS_OF - timedelta(days=1))
    )
    assert "EXCEEDS_RECEIVER_STORAGE" in validate_transfer_constraints(
        _ctx(receiver_total_storage_used=190)
    )


@pytest.mark.unit
def test_procurement_post_redistribution_moq_pack_and_caps() -> None:
    """Procurement uses unified SS, subtracts approved inbound transfers, and respects caps."""
    fac = FacilityInput(1, "F1", "Clinic", "PHC", 17.0, 78.0, 120, True, 100)
    med = MedicineInput(1, "M1", "Med", "units", 10, 20, 60, False, 2.0, Criticality.VITAL)
    fc = _const_forecast(1, 1, rate=2.0, std=0.5)
    lt = LeadTimeInput(1, 1, 10.0, 2.0, on_order_quantity=5, expected_delivery_date=None)
    ss = compute_safety_stock(
        daily_demand_mean=2.0, daily_demand_std=0.5, lead_time=lt, criticality=Criticality.VITAL
    )
    risk = StockoutRiskResult(
        facility_id=1,
        medicine_id=1,
        usable_stock=5,
        expired_stock_excluded=0,
        safety_stock=ss,
        days_to_stockout_p10=2.0,
        days_to_stockout_p50=2.5,
        days_to_stockout_p90=3.0,
        censored_p10=False,
        censored_p50=False,
        censored_p90=False,
        horizon_days=60,
        days_to_stockout_label="2.5 days",
        stockout_probability=0.99,
        risk_level=RiskLevel.CRITICAL,
        forecast_method=ForecastMethod.HOLT_WINTERS_DAMPED,
        confidence=ConfidenceLevel.HIGH,
        data_quality_flags=(),
        projected_usable_stock_p50=tuple(0.0 for _ in range(60)),
    )

    # Without approved inbound transfer -> rounded to pack_size (10), capped by storage/shelf
    recs_before = plan_procurement(
        facilities={1: fac},
        medicines={1: med},
        forecasts={(1, 1): fc},
        risks={(1, 1): risk},
        lead_times={(1, 1): lt},
        approved_inbound_by_pair={},
        storage_used_by_facility={1: 60},  # remaining storage = 60 < 80 raw pack-rounded order
        as_of_date=AS_OF,
    )
    assert len(recs_before) == 1
    assert recs_before[0].recommended_quantity % med.pack_size == 0
    assert recs_before[0].recommended_quantity == 60
    assert recs_before[0].capped_by_storage is True

    # With 40 approved inbound transfer units -> net position (5 + 5 + 40 = 50) > ROP -> NO order!
    recs_after = plan_procurement(
        facilities={1: fac},
        medicines={1: med},
        forecasts={(1, 1): fc},
        risks={(1, 1): risk},
        lead_times={(1, 1): lt},
        approved_inbound_by_pair={(1, 1): 40},
        storage_used_by_facility={1: 40},
        as_of_date=AS_OF,
    )
    assert recs_after == []


@pytest.mark.unit
def test_explanation_numbers_match_evidence_and_kpis_separate_realized_vs_proposed() -> None:
    """Every number in narrative comes from EvidenceBundle; KPIs separate approved vs proposed."""
    demo = generate_demo_scenario(as_of_date=AS_OF, seed=42)
    snap_proposed = run_network_pipeline(
        facilities=demo.facilities,
        medicines=demo.medicines,
        batches=demo.batches,
        consumption_by_pair=demo.consumption_by_pair,
        lead_times=demo.lead_times,
        distances=demo.distances,
        as_of_date=AS_OF,
        seed=42,
    )
    # Before any approval, realized wastage_avoided and stockouts_prevented MUST be 0
    assert snap_proposed.kpis.wastage_avoided_units == 0
    assert snap_proposed.kpis.stockouts_prevented == 0
    assert snap_proposed.kpis.potential_wastage_avoided_units > 0
    assert snap_proposed.kpis.potential_stockouts_prevented >= 1

    # With one approved transfer summary, realized KPIs reflect it cleanly
    first_tc = snap_proposed.transfer_candidates[0]
    med_cost = next(m.unit_cost for m in demo.medicines if m.id == first_tc.medicine_id)
    snap_approved = run_network_pipeline(
        facilities=demo.facilities,
        medicines=demo.medicines,
        batches=demo.batches,
        consumption_by_pair=demo.consumption_by_pair,
        lead_times=demo.lead_times,
        distances=demo.distances,
        as_of_date=AS_OF,
        seed=42,
        persisted_transfers=[
            PersistedTransferSummary(
                to_facility_id=first_tc.to_facility_id,
                medicine_id=first_tc.medicine_id,
                quantity=first_tc.quantity,
                status="APPROVED",
                risk_before=first_tc.risk_before,
                risk_after=first_tc.risk_after,
                expiry_units_rescued=first_tc.expiry_units_rescued,
                unit_cost=med_cost,
            )
        ],
    )
    assert snap_approved.kpis.wastage_avoided_units == first_tc.expiry_units_rescued
    assert snap_approved.kpis.stockouts_prevented >= 1

    # Verify explanation narrative directly reflects evidence fields
    ev = build_transfer_evidence(
        donor=demo.facilities[1],
        receiver=demo.facilities[0],
        medicine=demo.medicines[0],
        batch_code="DEMO-B-X-01",
        quantity=25,
        distance_km=28.0,
        eta_hours=0.7,
        receiver_forecast=snap_proposed.forecasts[(1, 1)],
        receiver_lead_time=demo.lead_times[(1, 1)],
        risk_before=snap_proposed.stockout_risks[(1, 1)],
        risk_after=snap_proposed.stockout_risks[(2, 1)],
        expiry_units_at_risk=25,
        expiry_units_saved=25,
    )
    assert f"{ev.usable_stock}" in ev.narrative
    assert f"{ev.daily_demand_p50:.2f}" in ev.narrative
    assert f"{ev.wastage_cost_saved:.2f}" in ev.narrative
