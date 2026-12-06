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

    def _load_facilities(self, scenario_key: str) -> list[FacilityInput]:
        stmt = select(Facility).where(Facility.scenario_key == scenario_key).order_by(Facility.id)
        return [
            FacilityInput(
                f.id,
                f.code,
                f.name,
                f.facility_type,
                f.latitude,
                f.longitude,
                f.storage_capacity_units,
                f.has_cold_chain,
                f.vehicle_capacity_units,
            )
            for f in self._db.execute(stmt).scalars().all()
        ]

    def _load_lead_times_and_medicines(
        self, scenario_key: str
    ) -> tuple[dict[tuple[int, int], LeadTimeInput], list[MedicineInput]]:
        stmt = select(SupplierLeadTime).where(SupplierLeadTime.scenario_key == scenario_key)
        lt_rows = self._db.execute(stmt).scalars().all()
        med_ids = {lt.medicine_id for lt in lt_rows}
        med_rows = (
            self._db.execute(select(Medicine).where(Medicine.id.in_(med_ids)).order_by(Medicine.id))
            .scalars()
            .all()
            if med_ids
            else []
        )
        medicines = [
            MedicineInput(
                m.id,
                m.code,
                m.generic_name,
                m.unit,
                m.pack_size,
                m.moq,
                m.shelf_life_days,
                m.requires_cold_chain,
                m.unit_cost,
                Criticality(m.criticality),
            )
            for m in med_rows
        ]
        lead_times = {
            (lt.facility_id, lt.medicine_id): LeadTimeInput(
                lt.facility_id,
                lt.medicine_id,
                lt.mean_lead_time_days,
                lt.std_lead_time_days,
                lt.on_order_quantity,
                lt.expected_delivery_date,
            )
            for lt in lt_rows
        }
        return lead_times, medicines

    def _load_batches(self, scenario_key: str) -> list[BatchInput]:
        stmt = (
            select(StockBatch)
            .where(StockBatch.scenario_key == scenario_key)
            .order_by(StockBatch.expiry_date, StockBatch.id)
        )
        return [
            BatchInput(
                b.id,
                b.batch_code,
                b.facility_id,
                b.medicine_id,
                b.quantity_on_hand,
                b.reserved_quantity,
                b.expiry_date,
                b.received_date,
            )
            for b in self._db.execute(stmt).scalars().all()
        ]

    def _load_consumption(self, scenario_key: str) -> dict[tuple[int, int], list[ConsumptionPoint]]:
        rows = self._db.execute(
            select(
                ConsumptionRecord.facility_id,
                ConsumptionRecord.medicine_id,
                ConsumptionRecord.consumption_date,
                ConsumptionRecord.quantity_consumed,
            )
            .where(ConsumptionRecord.scenario_key == scenario_key)
            .order_by(ConsumptionRecord.consumption_date)
        ).all()
        grouped: dict[tuple[int, int], list[ConsumptionPoint]] = defaultdict(list)
        for fid, mid, cdate, qty in rows:
            grouped[(int(fid), int(mid))].append(ConsumptionPoint(cdate, float(qty)))
        return dict(grouped)

    def _load_distances_and_transfers(
        self, scenario_key: str, med_cost: dict[int, float]
    ) -> tuple[dict[tuple[int, int], tuple[float, float]], list[PersistedTransferSummary]]:
        dist_rows = self._db.execute(
            select(
                FacilityDistance.from_facility_id,
                FacilityDistance.to_facility_id,
                FacilityDistance.distance_km,
                FacilityDistance.transit_hours,
            ).where(FacilityDistance.scenario_key == scenario_key)
        ).all()
        distances = {(int(s), int(d)): (float(k), float(h)) for s, d, k, h in dist_rows}
        t_rows = (
            self._db.execute(
                select(TransferProposal).where(
                    TransferProposal.scenario_key == scenario_key,
                    TransferProposal.status.in_(["PROPOSED", "APPROVED", "COMPLETED"]),
                )
            )
            .scalars()
            .all()
        )
        transfers = [
            PersistedTransferSummary(
                t.to_facility_id,
                t.medicine_id,
                t.quantity,
                t.status,
                RiskLevel(t.risk_before),
                RiskLevel(t.risk_after),
                t.expiry_units_rescued,
                med_cost.get(t.medicine_id, 0.0),
            )
            for t in t_rows
        ]
        return distances, transfers

    def load_scenario(self, scenario_key: str) -> LoadedScenario:
        """Fetch all entities for a scenario in 8 flat indexed queries (zero N+1)."""
        meta = self.get_metadata(scenario_key)
        facilities = self._load_facilities(scenario_key)
        lead_times, medicines = self._load_lead_times_and_medicines(scenario_key)
        batches = self._load_batches(scenario_key)
        consumption = self._load_consumption(scenario_key)
        distances, persisted = self._load_distances_and_transfers(
            scenario_key, {m.id: m.unit_cost for m in medicines}
        )
        return LoadedScenario(
            scenario_key,
            meta.as_of_date,
            meta.seed_value,
            meta.data_version,
            facilities,
            medicines,
            batches,
            consumption,
            lead_times,
            distances,
            persisted,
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
