"""Hypothesis property-based tests proving redistribution never violates any hard constraint."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.domain.config import DEFAULT_DOMAIN_CONFIG
from app.domain.depletion import evaluate_stockout_risk, simulate_receiver_consumable_before_expiry
from app.domain.expiry import evaluate_batch_expiry
from app.domain.redistribution import compute_donor_surplus, optimize_redistribution
from app.domain.simulator import build_distance_matrix
from app.domain.types import (
    BatchInput,
    ConfidenceLevel,
    Criticality,
    FacilityInput,
    ForecastMethod,
    ForecastResult,
    LeadTimeInput,
    MedicineInput,
)

AS_OF = date(2026, 6, 30)


@st.composite
def _network_strategy(draw: st.DrawFn) -> dict[str, object]:
    n_fac = draw(st.integers(min_value=2, max_value=4))
    n_med = draw(st.integers(min_value=1, max_value=2))

    facilities: dict[int, FacilityInput] = {}
    for fid in range(1, n_fac + 1):
        facilities[fid] = FacilityInput(
            id=fid,
            code=f"F{fid}",
            name=f"Facility {fid}",
            facility_type="CHC",
            latitude=17.3 + draw(st.floats(min_value=0.0, max_value=0.4)),
            longitude=78.3 + draw(st.floats(min_value=0.0, max_value=0.4)),
            storage_capacity_units=draw(st.integers(min_value=150, max_value=2000)),
            has_cold_chain=draw(st.booleans()),
            vehicle_capacity_units=draw(st.integers(min_value=10, max_value=300)),
        )

    medicines: dict[int, MedicineInput] = {}
    for mid in range(1, n_med + 1):
        medicines[mid] = MedicineInput(
            id=mid,
            code=f"M{mid}",
            generic_name=f"Medicine {mid}",
            unit="units",
            pack_size=5,
            moq=10,
            shelf_life_days=180,
            requires_cold_chain=draw(st.booleans()),
            unit_cost=2.0,
            criticality=Criticality.VITAL,
        )

    h = DEFAULT_DOMAIN_CONFIG.analysis_horizon_days
    batches_by_pair: dict[tuple[int, int], list[BatchInput]] = {}
    forecasts: dict[tuple[int, int], ForecastResult] = {}
    lead_times: dict[tuple[int, int], LeadTimeInput] = {}
    bid = 1

    for fid in facilities:
        for mid in medicines:
            rate = draw(st.floats(min_value=0.4, max_value=4.0))
            vals = tuple(round(rate, 3) for _ in range(h))
            forecasts[(fid, mid)] = ForecastResult(
                facility_id=fid,
                medicine_id=mid,
                method=ForecastMethod.HOLT_WINTERS_DAMPED,
                horizon_days=h,
                daily_p10=vals,
                daily_p50=vals,
                daily_p90=vals,
                mean_daily_demand=round(rate, 3),
                daily_residual_std=0.2,
                demand_trend_pct=0.0,
                observed_days=120,
                missing_days=0,
                confidence=ConfidenceLevel.HIGH,
                data_quality_flags=(),
                bootstrap_paths=tuple(vals for _ in range(25)),
            )
            lead_times[(fid, mid)] = LeadTimeInput(
                facility_id=fid,
                medicine_id=mid,
                mean_lead_time_days=draw(st.floats(min_value=4.0, max_value=14.0)),
                std_lead_time_days=1.0,
                on_order_quantity=0,
                expected_delivery_date=None,
            )
            n_batches = draw(st.integers(min_value=1, max_value=3))
            blist: list[BatchInput] = []
            for _ in range(n_batches):
                exp_offset = draw(st.integers(min_value=-10, max_value=150))
                qty = draw(st.integers(min_value=0, max_value=150))
                res = draw(st.integers(min_value=0, max_value=qty))
                blist.append(
                    BatchInput(
                        id=bid,
                        batch_code=f"B{bid}",
                        facility_id=fid,
                        medicine_id=mid,
                        quantity_on_hand=qty,
                        reserved_quantity=res,
                        expiry_date=AS_OF + timedelta(days=exp_offset),
                        received_date=AS_OF - timedelta(days=30),
                    )
                )
                bid += 1
            batches_by_pair[(fid, mid)] = blist

    return {
        "facilities": facilities,
        "medicines": medicines,
        "batches_by_pair": batches_by_pair,
        "forecasts": forecasts,
        "lead_times": lead_times,
        "distances": build_distance_matrix(list(facilities.values())),
    }


@pytest.mark.property
@settings(max_examples=35, deadline=None)
@given(net=_network_strategy())
def test_redistribution_invariants_hold_for_arbitrary_networks(net: dict[str, object]) -> None:
    """Property test: optimizer never violates any of the 7 hard constraints or double-allocates."""
    facilities: dict[int, FacilityInput] = net["facilities"]  # type: ignore[assignment]
    medicines: dict[int, MedicineInput] = net["medicines"]  # type: ignore[assignment]
    batches_by_pair: dict[tuple[int, int], list[BatchInput]] = net["batches_by_pair"]  # type: ignore[assignment]
    forecasts: dict[tuple[int, int], ForecastResult] = net["forecasts"]  # type: ignore[assignment]
    lead_times: dict[tuple[int, int], LeadTimeInput] = net["lead_times"]  # type: ignore[assignment]
    distances: dict[tuple[int, int], tuple[float, float]] = net["distances"]  # type: ignore[assignment]

    cfg = DEFAULT_DOMAIN_CONFIG
    risks = {}
    expiry_by_batch = {}
    batch_by_id = {}
    for pair, blist in batches_by_pair.items():
        for b in blist:
            batch_by_id[b.id] = b
        risk = evaluate_stockout_risk(
            forecast=forecasts[pair],
            batches=blist,
            lead_time=lead_times[pair],
            medicine=medicines[pair[1]],
            as_of_date=AS_OF,
            rng=np.random.default_rng(42 + pair[0] * 10 + pair[1]),
            config=cfg,
        )
        risks[pair] = risk
        surplus = compute_donor_surplus(
            usable_stock=risk.usable_stock,
            forecast=forecasts[pair],
            safety_stock=risk.safety_stock,
            config=cfg,
        )
        for ex in evaluate_batch_expiry(
            batches=blist,
            forecast=forecasts[pair],
            medicine=medicines[pair[1]],
            as_of_date=AS_OF,
            donor_has_surplus=surplus > 0,
            config=cfg,
        ):
            expiry_by_batch[ex.batch_id] = ex

    proposals = optimize_redistribution(
        facilities=facilities,
        medicines=medicines,
        batches_by_pair=batches_by_pair,
        forecasts=forecasts,
        risks=risks,
        expiry_by_batch=expiry_by_batch,
        lead_times=lead_times,
        distances=distances,
        as_of_date=AS_OF,
        seed=42,
        config=cfg,
    )

    alloc_per_batch: dict[int, int] = defaultdict(int)
    alloc_per_donor_pair: dict[tuple[int, int], int] = defaultdict(int)
    alloc_per_donor_vehicle: dict[int, int] = defaultdict(int)

    for prop in proposals:
        batch = batch_by_id[prop.batch_id]
        donor = facilities[prop.from_facility_id]
        rec = facilities[prop.to_facility_id]
        med = medicines[prop.medicine_id]

        # Positive quantity, distinct facilities, never expired stock
        assert prop.quantity > 0
        assert prop.from_facility_id != prop.to_facility_id
        assert batch.expiry_date > AS_OF

        # Cold-chain & max distance
        if med.requires_cold_chain:
            assert donor.has_cold_chain and rec.has_cold_chain
        assert prop.distance_km <= cfg.max_transfer_distance_km

        # P10 + dispatch buffer transit feasibility
        rec_risk = risks[(rec.id, med.id)]
        if not rec_risk.censored_p10:
            assert rec_risk.days_to_stockout_p10 is not None
            assert (
                prop.eta_hours / 24.0 + cfg.dispatch_buffer_days
            ) < rec_risk.days_to_stockout_p10

        # Remaining shelf life on arrival >= min AND receiver consumes before expiry
        assert prop.remaining_shelf_life_on_arrival_days >= cfg.min_transfer_shelf_life_days
        arrival = AS_OF + timedelta(
            days=max(1, int(np.ceil(prop.eta_hours / 24.0 + cfg.dispatch_buffer_days)))
        )
        max_cons = simulate_receiver_consumable_before_expiry(
            existing_batches=batches_by_pair[(rec.id, med.id)],
            incoming_expiry_date=batch.expiry_date,
            incoming_qty=prop.quantity,
            arrival_date=arrival,
            daily_p50=forecasts[(rec.id, med.id)].daily_p50,
            as_of_date=AS_OF,
        )
        assert prop.quantity <= max_cons

        alloc_per_batch[batch.id] += prop.quantity
        alloc_per_donor_pair[(donor.id, med.id)] += prop.quantity
        alloc_per_donor_vehicle[donor.id] += prop.quantity

    # Never allocate more than available per batch (zero double allocation)
    for bid, total_alloc in alloc_per_batch.items():
        assert total_alloc <= batch_by_id[bid].available_quantity

    # Never leave donor below safety stock
    for pair, total_out in alloc_per_donor_pair.items():
        assert (risks[pair].usable_stock - total_out) >= risks[pair].safety_stock - 1e-6

    # Never exceed donor vehicle capacity
    for fid, total_veh in alloc_per_donor_vehicle.items():
        assert total_veh <= facilities[fid].vehicle_capacity_units
