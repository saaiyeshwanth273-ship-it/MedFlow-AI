"""Inventory, consumption history, lead-time, distance, and simulation-clock models."""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(UTC)


class SimulationMetadata(Base):
    """Persisted simulation clock (as_of_date) and cache-invalidation data_version."""

    __tablename__ = "simulation_metadata"
    __table_args__ = (
        CheckConstraint("scenario_key IN ('main', 'demo')", name="ck_sim_meta_scenario"),
        CheckConstraint("data_version >= 1", name="ck_sim_meta_version"),
    )

    scenario_key: Mapped[str] = mapped_column(String(16), primary_key=True)
    as_of_date: Mapped[date] = mapped_column(Date, nullable=False)
    seed_value: Mapped[int] = mapped_column(Integer, nullable=False)
    data_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    seeded_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class Facility(Base):
    """Simulated healthcare facility with storage, cold-chain, and vehicle constraints."""

    __tablename__ = "facilities"
    __table_args__ = (
        UniqueConstraint("scenario_key", "code", name="uq_facilities_scenario_code"),
        CheckConstraint(
            "facility_type IN ('DISTRICT_HOSPITAL', 'CHC', 'PHC')", name="ck_facilities_type"
        ),
        CheckConstraint("storage_capacity_units > 0", name="ck_facilities_storage_pos"),
        CheckConstraint("vehicle_capacity_units > 0", name="ck_facilities_vehicle_pos"),
        Index("ix_facilities_scenario", "scenario_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_key: Mapped[str] = mapped_column(String(16), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    facility_type: Mapped[str] = mapped_column(String(32), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    storage_capacity_units: Mapped[int] = mapped_column(Integer, nullable=False)
    has_cold_chain: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    vehicle_capacity_units: Mapped[int] = mapped_column(Integer, nullable=False)


class Medicine(Base):
    """Essential generic medicine catalog item (zero patient data)."""

    __tablename__ = "medicines"
    __table_args__ = (
        CheckConstraint("pack_size > 0", name="ck_medicines_pack_pos"),
        CheckConstraint("moq > 0", name="ck_medicines_moq_pos"),
        CheckConstraint("shelf_life_days > 0", name="ck_medicines_shelf_pos"),
        CheckConstraint("unit_cost >= 0", name="ck_medicines_cost_nonneg"),
        CheckConstraint(
            "criticality IN ('VITAL', 'ESSENTIAL', 'NECESSARY')", name="ck_medicines_crit"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    generic_name: Mapped[str] = mapped_column(String(128), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    pack_size: Mapped[int] = mapped_column(Integer, nullable=False)
    moq: Mapped[int] = mapped_column(Integer, nullable=False)
    shelf_life_days: Mapped[int] = mapped_column(Integer, nullable=False)
    requires_cold_chain: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    unit_cost: Mapped[float] = mapped_column(Float, nullable=False)
    criticality: Mapped[str] = mapped_column(String(16), nullable=False, default="ESSENTIAL")


class StockBatch(Base):
    """Individual lot/batch of a medicine at a facility with FEFO expiry & optimistic lock."""

    __tablename__ = "stock_batches"
    __table_args__ = (
        UniqueConstraint(
            "scenario_key", "facility_id", "medicine_id", "batch_code", name="uq_batch_code"
        ),
        CheckConstraint("quantity_on_hand >= 0", name="ck_batch_qty_nonneg"),
        CheckConstraint("reserved_quantity >= 0", name="ck_batch_res_nonneg"),
        CheckConstraint("reserved_quantity <= quantity_on_hand", name="ck_batch_res_lte_qty"),
        CheckConstraint("expiry_date >= received_date", name="ck_batch_exp_gte_rec"),
        Index("ix_stock_batches_fefo", "scenario_key", "facility_id", "medicine_id", "expiry_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_key: Mapped[str] = mapped_column(String(16), nullable=False)
    batch_code: Mapped[str] = mapped_column(String(64), nullable=False)
    facility_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("facilities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    medicine_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("medicines.id", ondelete="CASCADE"), nullable=False, index=True
    )
    quantity_on_hand: Mapped[int] = mapped_column(Integer, nullable=False)
    reserved_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    received_date: Mapped[date] = mapped_column(Date, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class ConsumptionRecord(Base):
    """Daily aggregated consumption per facility-medicine (zero patient PHI)."""

    __tablename__ = "consumption_records"
    __table_args__ = (
        UniqueConstraint(
            "scenario_key",
            "facility_id",
            "medicine_id",
            "consumption_date",
            name="uq_consumption_day",
        ),
        CheckConstraint("quantity_consumed >= 0", name="ck_consumption_nonneg"),
        Index(
            "ix_consumption_series",
            "scenario_key",
            "facility_id",
            "medicine_id",
            "consumption_date",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_key: Mapped[str] = mapped_column(String(16), nullable=False)
    facility_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("facilities.id", ondelete="CASCADE"), nullable=False
    )
    medicine_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("medicines.id", ondelete="CASCADE"), nullable=False
    )
    consumption_date: Mapped[date] = mapped_column(Date, nullable=False)
    quantity_consumed: Mapped[float] = mapped_column(Float, nullable=False)


class SupplierLeadTime(Base):
    """Supplier lead-time statistics and on-order pipeline per facility-medicine."""

    __tablename__ = "supplier_lead_times"
    __table_args__ = (
        UniqueConstraint("scenario_key", "facility_id", "medicine_id", name="uq_lead_time_pair"),
        CheckConstraint("mean_lead_time_days > 0", name="ck_lt_mean_pos"),
        CheckConstraint("std_lead_time_days >= 0", name="ck_lt_std_nonneg"),
        CheckConstraint("on_order_quantity >= 0", name="ck_lt_on_order_nonneg"),
        Index("ix_lead_time_scenario", "scenario_key", "facility_id", "medicine_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_key: Mapped[str] = mapped_column(String(16), nullable=False)
    facility_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("facilities.id", ondelete="CASCADE"), nullable=False
    )
    medicine_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("medicines.id", ondelete="CASCADE"), nullable=False
    )
    mean_lead_time_days: Mapped[float] = mapped_column(Float, nullable=False)
    std_lead_time_days: Mapped[float] = mapped_column(Float, nullable=False)
    on_order_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expected_delivery_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class FacilityDistance(Base):
    """Precomputed road-adjusted distance and transit time matrix between facilities."""

    __tablename__ = "facility_distances"
    __table_args__ = (
        UniqueConstraint(
            "scenario_key", "from_facility_id", "to_facility_id", name="uq_distance_pair"
        ),
        CheckConstraint("distance_km >= 0", name="ck_dist_nonneg"),
        CheckConstraint("transit_hours >= 0", name="ck_transit_nonneg"),
        Index("ix_distance_scenario_from", "scenario_key", "from_facility_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_key: Mapped[str] = mapped_column(String(16), nullable=False)
    from_facility_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("facilities.id", ondelete="CASCADE"), nullable=False
    )
    to_facility_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("facilities.id", ondelete="CASCADE"), nullable=False
    )
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    transit_hours: Mapped[float] = mapped_column(Float, nullable=False)
