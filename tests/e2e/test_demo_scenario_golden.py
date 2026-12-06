"""Golden End-to-End Test (Phase 1A Thin Slice): Canonical A/B/C x X/Y/Z Demo Scenario."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.config import Settings
from app.db.models import (
    ConsumptionRecord,
    Facility,
    FacilityDistance,
    Medicine,
    SimulationMetadata,
    StockBatch,
    SupplierLeadTime,
)
from app.db.session import build_engine, create_session_factory
from app.domain.pipeline import run_network_pipeline
from app.domain.types import (
    BatchInput,
    ConsumptionPoint,
    Criticality,
    ExpiryAction,
    FacilityInput,
    LeadTimeInput,
    MedicineInput,
    RiskLevel,
)
from scripts.seed import seed_database


@pytest.mark.e2e
def test_demo_scenario_abc_golden_slice(tmp_path: Path) -> None:
    """Verify seed -> persisted as_of_date -> forecast -> FEFO -> A/B/C transfer -> explanation."""
    db_path = tmp_path / "golden_demo.db"
    cfg = Settings(
        app_env="development",
        database_url=f"sqlite:///{db_path.as_posix()}",
        seed_value=42,
        simulation_as_of_date=date(2026, 6, 30),
    )
    seed_database(cfg)

    engine = build_engine(cfg.database_url)
    session_factory = create_session_factory(engine)
    with session_factory() as db:
        meta = db.get(SimulationMetadata, "demo")
        assert meta is not None
        assert meta.as_of_date == date(2026, 6, 30)

        fac_rows = (
            db.execute(
                select(Facility).where(Facility.scenario_key == "demo").order_by(Facility.code)
            )
            .scalars()
            .all()
        )
        med_rows = (
            db.execute(select(Medicine).where(Medicine.code.in_(["MED-X", "MED-Y", "MED-Z"])))
            .scalars()
            .all()
        )
        batch_rows = (
            db.execute(select(StockBatch).where(StockBatch.scenario_key == "demo")).scalars().all()
        )
        cons_rows = (
            db.execute(select(ConsumptionRecord).where(ConsumptionRecord.scenario_key == "demo"))
            .scalars()
            .all()
        )
        lt_rows = (
            db.execute(select(SupplierLeadTime).where(SupplierLeadTime.scenario_key == "demo"))
            .scalars()
            .all()
        )
        dist_rows = (
            db.execute(select(FacilityDistance).where(FacilityDistance.scenario_key == "demo"))
            .scalars()
            .all()
        )

        facilities = [
            FacilityInput(
                id=f.id,
                code=f.code,
                name=f.name,
                facility_type=f.facility_type,
                latitude=f.latitude,
                longitude=f.longitude,
                storage_capacity_units=f.storage_capacity_units,
                has_cold_chain=f.has_cold_chain,
                vehicle_capacity_units=f.vehicle_capacity_units,
            )
            for f in fac_rows
        ]
        medicines = [
            MedicineInput(
                id=m.id,
                code=m.code,
                generic_name=m.generic_name,
                unit=m.unit,
                pack_size=m.pack_size,
                moq=m.moq,
                shelf_life_days=m.shelf_life_days,
                requires_cold_chain=m.requires_cold_chain,
                unit_cost=m.unit_cost,
                criticality=Criticality(m.criticality),
            )
            for m in med_rows
        ]
        batches = [
            BatchInput(
                id=b.id,
                batch_code=b.batch_code,
                facility_id=b.facility_id,
                medicine_id=b.medicine_id,
                quantity_on_hand=b.quantity_on_hand,
                reserved_quantity=b.reserved_quantity,
                expiry_date=b.expiry_date,
                received_date=b.received_date,
            )
            for b in batch_rows
        ]
        cons_map: dict[tuple[int, int], list[ConsumptionPoint]] = {}
        for c in cons_rows:
            cons_map.setdefault((c.facility_id, c.medicine_id), []).append(
                ConsumptionPoint(
                    consumption_date=c.consumption_date, quantity_consumed=c.quantity_consumed
                )
            )
        lt_map = {
            (lt.facility_id, lt.medicine_id): LeadTimeInput(
                facility_id=lt.facility_id,
                medicine_id=lt.medicine_id,
                mean_lead_time_days=lt.mean_lead_time_days,
                std_lead_time_days=lt.std_lead_time_days,
                on_order_quantity=lt.on_order_quantity,
                expected_delivery_date=lt.expected_delivery_date,
            )
            for lt in lt_rows
        }
        dist_map = {
            (d.from_facility_id, d.to_facility_id): (d.distance_km, d.transit_hours)
            for d in dist_rows
        }

    engine.dispose()

    fac_by_code = {f.code: f for f in facilities}
    med_by_code = {m.code: m for m in medicines}

    # Verify exact problem statement usable stock quantities: X: 5/100/20, Y: 80/10/15, Z: 20/15/120
    def _stock(f_code: str, m_code: str) -> int:
        fid, mid = fac_by_code[f_code].id, med_by_code[m_code].id
        return sum(
            b.available_quantity for b in batches if b.facility_id == fid and b.medicine_id == mid
        )

    assert (_stock("FAC-A", "MED-X"), _stock("FAC-B", "MED-X"), _stock("FAC-C", "MED-X")) == (
        5,
        100,
        20,
    )
    assert (_stock("FAC-A", "MED-Y"), _stock("FAC-B", "MED-Y"), _stock("FAC-C", "MED-Y")) == (
        80,
        10,
        15,
    )
    assert (_stock("FAC-A", "MED-Z"), _stock("FAC-B", "MED-Z"), _stock("FAC-C", "MED-Z")) == (
        20,
        15,
        120,
    )

    snapshot = run_network_pipeline(
        facilities=facilities,
        medicines=medicines,
        batches=batches,
        consumption_by_pair=cons_map,
        lead_times=lt_map,
        distances=dist_map,
        as_of_date=meta.as_of_date,
        seed=meta.seed_value,
    )

    fac_a, fac_b, fac_c = fac_by_code["FAC-A"], fac_by_code["FAC-B"], fac_by_code["FAC-C"]
    med_x, med_y, med_z = med_by_code["MED-X"], med_by_code["MED-Y"], med_by_code["MED-Z"]

    # 1. All three canonical deficit pairs are CRITICAL with realistic high stockout risk
    risk_a_x = snapshot.stockout_risks[(fac_a.id, med_x.id)]
    assert risk_a_x.risk_level == RiskLevel.CRITICAL
    assert risk_a_x.days_to_stockout_p50 is not None
    assert 3.0 <= risk_a_x.days_to_stockout_p50 <= 5.0
    assert risk_a_x.stockout_probability is not None and risk_a_x.stockout_probability >= 0.85

    risk_b_y = snapshot.stockout_risks[(fac_b.id, med_y.id)]
    assert risk_b_y.risk_level == RiskLevel.CRITICAL
    assert risk_b_y.stockout_probability is not None and risk_b_y.stockout_probability >= 0.85

    risk_b_z = snapshot.stockout_risks[(fac_b.id, med_z.id)]
    assert risk_b_z.risk_level == RiskLevel.CRITICAL
    assert risk_b_z.stockout_probability is not None and risk_b_z.stockout_probability >= 0.85

    # 2. All three surplus donor pairs (B/X, A/Y, C/Z) flag expiry risk with REDISTRIBUTE action
    for donor, med in [(fac_b, med_x), (fac_a, med_y), (fac_c, med_z)]:
        donor_expiry = [
            e
            for e in snapshot.expiry_results
            if e.facility_id == donor.id and e.medicine_id == med.id
        ]
        assert any(
            e.units_at_risk > 0 and e.recommended_action == ExpiryAction.REDISTRIBUTE
            for e in donor_expiry
        ), f"Expected expiry REDISTRIBUTE action for {donor.code}/{med.code}"

    # 3. Optimizer proposes constrained transfers for Medicine X (B->A), Y (A->B), and Z (C->B)
    expected_routes = [
        (fac_b, fac_a, med_x),
        (fac_a, fac_b, med_y),
        (fac_c, fac_b, med_z),
    ]
    for donor, receiver, med in expected_routes:
        matches = [
            t
            for t in snapshot.transfer_candidates
            if t.from_facility_id == donor.id
            and t.to_facility_id == receiver.id
            and t.medicine_id == med.id
        ]
        assert len(matches) == 1, f"Expected transfer {donor.code}->{receiver.code} for {med.code}"
        transfer = matches[0]
        assert transfer.quantity > 0
        assert transfer.expiry_units_rescued > 0
        assert transfer.stockout_prob_after < transfer.stockout_prob_before
        assert transfer.risk_after in (RiskLevel.LOW, RiskLevel.MEDIUM)
        assert transfer.remaining_shelf_life_on_arrival_days >= 14

        # 4. Explanation is grounded in structured evidence without deterministic 100%/0% claims
        ev = transfer.evidence
        assert str(transfer.quantity) in ev.narrative
        assert receiver.name in ev.narrative and donor.name in ev.narrative
        assert re.search(r"(<1%|>99%|\d+\.\d+%)", ev.narrative)
        assert "100.0%" not in ev.narrative
        assert "0.0%" not in ev.narrative
        assert ev.wastage_cost_saved > 0
