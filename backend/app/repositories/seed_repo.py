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


def _clear_scenario(db: Session, sc: str) -> None:
    for model in (
        TransferProposal,
        ProcurementProposal,
        ConsumptionRecord,
        StockBatch,
        SupplierLeadTime,
        FacilityDistance,
        Facility,
        SimulationMetadata,
    ):
        db.execute(delete(model).where(model.scenario_key == sc))
    db.flush()


def _upsert_medicines(db: Session, data: SimulatedScenarioData) -> dict[int, int]:
    existing = {m.code: m.id for m in db.execute(select(Medicine)).scalars().all()}
    med_id_map: dict[int, int] = {}
    for med in data.medicines:
        if med.code not in existing:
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
            existing[med.code] = orm_med.id
        med_id_map[med.id] = existing[med.code]
    return med_id_map


def _insert_facilities(
    db: Session, data: SimulatedScenarioData
) -> tuple[dict[int, int], dict[str, int]]:
    fac_id_map: dict[int, int] = {}
    fac_code_to_id: dict[str, int] = {}
    for fac in data.facilities:
        orm_fac = Facility(
            scenario_key=data.scenario_key,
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
    return fac_id_map, fac_code_to_id


def _insert_batches_and_consumption(
    db: Session,
    data: SimulatedScenarioData,
    fac_id_map: dict[int, int],
    med_id_map: dict[int, int],
) -> None:
    sc = data.scenario_key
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


def _insert_lead_times_and_distances(
    db: Session,
    data: SimulatedScenarioData,
    fac_id_map: dict[int, int],
    med_id_map: dict[int, int],
) -> None:
    sc = data.scenario_key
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
                distance_km=dkm,
                transit_hours=th,
            )
            for (src, dst), (dkm, th) in data.distances.items()
        ]
    )


def persist_scenario(db: Session, data: SimulatedScenarioData) -> dict[str, int]:
    """Replace one scenario's inventory, history, and proposals deterministically."""
    _clear_scenario(db, data.scenario_key)
    db.add(
        SimulationMetadata(
            scenario_key=data.scenario_key,
            as_of_date=data.as_of_date,
            seed_value=data.seed_value,
            data_version=1,
        )
    )
    med_id_map = _upsert_medicines(db, data)
    fac_id_map, fac_code_to_id = _insert_facilities(db, data)
    _insert_batches_and_consumption(db, data, fac_id_map, med_id_map)
    _insert_lead_times_and_distances(db, data, fac_id_map, med_id_map)
    db.flush()
    return fac_code_to_id
