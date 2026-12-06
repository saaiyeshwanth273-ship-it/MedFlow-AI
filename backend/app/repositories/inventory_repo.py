"""Batch-loading inventory repository (zero N+1 queries) and simulation-clock access."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.db.models import (
    ConsumptionRecord,
    Facility,
    FacilityDistance,
    Medicine,
    SimulationMetadata,
    StockBatch,
    SupplierLeadTime,
    TransferProposal,
)
from app.domain.pipeline import PersistedTransferSummary
from app.domain.types import (
    BatchInput,
    ConsumptionPoint,
    Criticality,
    FacilityInput,
    LeadTimeInput,
    MedicineInput,
    RiskLevel,
)


@dataclass(frozen=True)
class LoadedScenario:
    """Complete scenario state fetched in constant flat SQL queries (no N+1)."""

    scenario_key: str
    as_of_date: date
    seed_value: int
    data_version: int
    facilities: list[FacilityInput]
    medicines: list[MedicineInput]
    batches: list[BatchInput]
    consumption_by_pair: dict[tuple[int, int], list[ConsumptionPoint]]
    lead_times: dict[tuple[int, int], LeadTimeInput]
    distances: dict[tuple[int, int], tuple[float, float]]
    persisted_transfers: list[PersistedTransferSummary]


class InventoryRepository:
    """Reads and updates scenario inventory, metadata, and reference catalogs cleanly."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def get_metadata(self, scenario_key: str) -> SimulationMetadata:
        """Return persisted SimulationMetadata (authoritative as_of_date + data_version)."""
        meta = self._db.get(SimulationMetadata, scenario_key)
        if meta is None:
            raise NotFoundError(
                f"Scenario '{scenario_key}' is not seeded.", code="SCENARIO_MISSING"
            )
        return meta

    def bump_data_version(self, scenario_key: str) -> int:
        """Atomically increment data_version so cached analytics snapshots invalidate."""
        stmt = (
            update(SimulationMetadata)
            .where(SimulationMetadata.scenario_key == scenario_key)
            .values(data_version=SimulationMetadata.data_version + 1)
        )
        self._db.execute(stmt)
        self._db.flush()
        meta = self.get_metadata(scenario_key)
        self._db.refresh(meta)
        return meta.data_version

    def load_scenario(self, scenario_key: str) -> LoadedScenario:
        """Fetch all entities for a scenario in 8 flat indexed queries (zero N+1)."""
        meta = self.get_metadata(scenario_key)

        fac_rows = (
            self._db.execute(
                select(Facility).where(Facility.scenario_key == scenario_key).order_by(Facility.id)
            )
            .scalars()
            .all()
        )
        lt_rows = (
            self._db.execute(
                select(SupplierLeadTime).where(SupplierLeadTime.scenario_key == scenario_key)
            )
            .scalars()
            .all()
        )
        med_ids = {lt.medicine_id for lt in lt_rows}
        med_rows = (
            self._db.execute(select(Medicine).where(Medicine.id.in_(med_ids)).order_by(Medicine.id))
            .scalars()
            .all()
            if med_ids
            else []
        )
        batch_rows = (
            self._db.execute(
                select(StockBatch)
                .where(StockBatch.scenario_key == scenario_key)
                .order_by(StockBatch.expiry_date, StockBatch.id)
            )
            .scalars()
            .all()
        )
        cons_rows = self._db.execute(
            select(
                ConsumptionRecord.facility_id,
                ConsumptionRecord.medicine_id,
                ConsumptionRecord.consumption_date,
                ConsumptionRecord.quantity_consumed,
            )
            .where(ConsumptionRecord.scenario_key == scenario_key)
            .order_by(ConsumptionRecord.consumption_date)
        ).all()
        dist_rows = self._db.execute(
            select(
                FacilityDistance.from_facility_id,
                FacilityDistance.to_facility_id,
                FacilityDistance.distance_km,
                FacilityDistance.transit_hours,
            ).where(FacilityDistance.scenario_key == scenario_key)
        ).all()
        transfer_rows = (
            self._db.execute(
                select(TransferProposal).where(
                    TransferProposal.scenario_key == scenario_key,
                    TransferProposal.status.in_(["PROPOSED", "APPROVED", "COMPLETED"]),
                )
            )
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
        med_cost = {m.id: m.unit_cost for m in medicines}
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
        cons_by_pair: dict[tuple[int, int], list[ConsumptionPoint]] = defaultdict(list)
        for fid, mid, cdate, qty in cons_rows:
            cons_by_pair[(int(fid), int(mid))].append(
                ConsumptionPoint(consumption_date=cdate, quantity_consumed=float(qty))
            )
        lead_times = {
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
        distances = {
            (int(src), int(dst)): (float(dkm), float(th)) for src, dst, dkm, th in dist_rows
        }
        persisted = [
            PersistedTransferSummary(
                to_facility_id=t.to_facility_id,
                medicine_id=t.medicine_id,
                quantity=t.quantity,
                status=t.status,
                risk_before=RiskLevel(t.risk_before),
                risk_after=RiskLevel(t.risk_after),
                expiry_units_rescued=t.expiry_units_rescued,
                unit_cost=med_cost.get(t.medicine_id, 0.0),
            )
            for t in transfer_rows
        ]

        return LoadedScenario(
            scenario_key=scenario_key,
            as_of_date=meta.as_of_date,
            seed_value=meta.seed_value,
            data_version=meta.data_version,
            facilities=facilities,
            medicines=medicines,
            batches=batches,
            consumption_by_pair=dict(cons_by_pair),
            lead_times=lead_times,
            distances=distances,
            persisted_transfers=persisted,
        )

    def get_batch_by_id(self, batch_id: int) -> StockBatch | None:
        """Fetch a StockBatch row by primary key."""
        return self._db.get(StockBatch, batch_id)

    def get_lead_time_row(
        self, scenario_key: str, facility_id: int, medicine_id: int
    ) -> SupplierLeadTime | None:
        """Fetch SupplierLeadTime row for simulated procurement updates."""
        stmt = select(SupplierLeadTime).where(
            SupplierLeadTime.scenario_key == scenario_key,
            SupplierLeadTime.facility_id == facility_id,
            SupplierLeadTime.medicine_id == medicine_id,
        )
        return self._db.execute(stmt).scalar_one_or_none()
