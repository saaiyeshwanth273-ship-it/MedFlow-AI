"""Deterministic scenario persistence helper shared by seed.py and demo reset."""

from __future__ import annotations

from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from app.db.models import (
    ConsumptionRecord,
    Facility,
    FacilityDistance,
    Medicine,
    ProcurementProposal,
    SimulationMetadata,
    StockBatch,
    SupplierLeadTime,
    TransferProposal,
)
from app.domain.simulator import SimulatedScenarioData


def persist_scenario(db: Session, data: SimulatedScenarioData) -> dict[str, int]:
    """Replace one scenario's inventory, history, and proposals deterministically."""
    sc = data.scenario_key
    db.execute(delete(TransferProposal).where(TransferProposal.scenario_key == sc))
    db.execute(delete(ProcurementProposal).where(ProcurementProposal.scenario_key == sc))
    db.execute(delete(ConsumptionRecord).where(ConsumptionRecord.scenario_key == sc))
    db.execute(delete(StockBatch).where(StockBatch.scenario_key == sc))
    db.execute(delete(SupplierLeadTime).where(SupplierLeadTime.scenario_key == sc))
    db.execute(delete(FacilityDistance).where(FacilityDistance.scenario_key == sc))
    db.execute(delete(Facility).where(Facility.scenario_key == sc))
    db.execute(delete(SimulationMetadata).where(SimulationMetadata.scenario_key == sc))
    db.flush()

    db.add(
        SimulationMetadata(
            scenario_key=sc,
            as_of_date=data.as_of_date,
            seed_value=data.seed_value,
            data_version=1,
        )
    )

    existing_meds = {m.code: m.id for m in db.execute(select(Medicine)).scalars().all()}
    med_id_map: dict[int, int] = {}
    for med in data.medicines:
        if med.code not in existing_meds:
            orm_med = Medicine(
                code=med.code,
                generic_name=med.generic_name,
                unit=med.unit,
                pack_size=med.pack_size,
                moq=med.moq,
                shelf_life_days=med.shelf_life_days,
                requires_cold_chain=med.requires_cold_chain,
                unit_cost=med.unit_cost,
                criticality=med.criticality.value,
            )
            db.add(orm_med)
            db.flush()
            existing_meds[med.code] = orm_med.id
        med_id_map[med.id] = existing_meds[med.code]

    fac_id_map: dict[int, int] = {}
    fac_code_to_id: dict[str, int] = {}
    for fac in data.facilities:
        orm_fac = Facility(
            scenario_key=sc,
            code=fac.code,
            name=fac.name,
            facility_type=fac.facility_type,
            latitude=fac.latitude,
            longitude=fac.longitude,
            storage_capacity_units=fac.storage_capacity_units,
            has_cold_chain=fac.has_cold_chain,
            vehicle_capacity_units=fac.vehicle_capacity_units,
        )
        db.add(orm_fac)
        db.flush()
        fac_id_map[fac.id] = orm_fac.id
        fac_code_to_id[fac.code] = orm_fac.id

    db.add_all(
        [
            StockBatch(
                scenario_key=sc,
                batch_code=b.batch_code,
                facility_id=fac_id_map[b.facility_id],
                medicine_id=med_id_map[b.medicine_id],
                quantity_on_hand=b.quantity_on_hand,
                reserved_quantity=b.reserved_quantity,
                expiry_date=b.expiry_date,
                received_date=b.received_date,
            )
            for b in data.batches
        ]
    )
    cons_dicts = [
        {
            "scenario_key": sc,
            "facility_id": fac_id_map[fid],
            "medicine_id": med_id_map[mid],
            "consumption_date": pt.consumption_date,
            "quantity_consumed": pt.quantity_consumed,
        }
        for (fid, mid), pts in data.consumption_by_pair.items()
        for pt in pts
    ]
    if cons_dicts:
        db.execute(insert(ConsumptionRecord), cons_dicts)
    db.add_all(
        [
            SupplierLeadTime(
                scenario_key=sc,
                facility_id=fac_id_map[lt.facility_id],
                medicine_id=med_id_map[lt.medicine_id],
                mean_lead_time_days=lt.mean_lead_time_days,
                std_lead_time_days=lt.std_lead_time_days,
                on_order_quantity=lt.on_order_quantity,
                expected_delivery_date=lt.expected_delivery_date,
            )
            for lt in data.lead_times.values()
        ]
    )
    db.add_all(
        [
            FacilityDistance(
                scenario_key=sc,
                from_facility_id=fac_id_map[src],
                to_facility_id=fac_id_map[dst],
                distance_km=dist_km,
                transit_hours=transit_h,
            )
            for (src, dst), (dist_km, transit_h) in data.distances.items()
        ]
    )
    db.flush()
    return fac_code_to_id
