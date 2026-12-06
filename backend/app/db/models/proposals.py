"""Redistribution transfer and procurement proposal models with optimistic locking."""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(UTC)


class TransferProposal(Base):
    """Human-approved stock redistribution proposal (never auto-executed)."""

    __tablename__ = "transfer_proposals"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_transfer_qty_pos"),
        CheckConstraint("from_facility_id != to_facility_id", name="ck_transfer_distinct_fac"),
        CheckConstraint(
            "status IN ('PROPOSED', 'APPROVED', 'REJECTED', 'COMPLETED', 'EXPIRED')",
            name="ck_transfer_status",
        ),
        CheckConstraint("proposal_source IN ('OPTIMIZER', 'HUMAN')", name="ck_transfer_source"),
        Index("ix_transfer_scenario_status", "scenario_key", "status"),
        Index("ix_transfer_from_fac", "from_facility_id"),
        Index("ix_transfer_to_fac", "to_facility_id"),
        Index("ix_transfer_batch", "batch_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_key: Mapped[str] = mapped_column(String(16), nullable=False)
    from_facility_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("facilities.id", ondelete="CASCADE"), nullable=False
    )
    to_facility_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("facilities.id", ondelete="CASCADE"), nullable=False
    )
    medicine_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("medicines.id", ondelete="CASCADE"), nullable=False
    )
    batch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("stock_batches.id", ondelete="CASCADE"), nullable=False
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    eta_hours: Mapped[float] = mapped_column(Float, nullable=False)
    remaining_shelf_life_on_arrival_days: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_cost: Mapped[float] = mapped_column(Float, nullable=False)
    risk_before: Mapped[str] = mapped_column(String(16), nullable=False)
    risk_after: Mapped[str] = mapped_column(String(16), nullable=False)
    stockout_prob_before: Mapped[float] = mapped_column(Float, nullable=False)
    stockout_prob_after: Mapped[float] = mapped_column(Float, nullable=False)
    expiry_units_rescued: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PROPOSED")
    proposal_source: Mapped[str] = mapped_column(String(16), nullable=False, default="OPTIMIZER")
    expires_on_date: Mapped[date] = mapped_column(Date, nullable=False)
    requested_by_user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    decided_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decision_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    explanation_json: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )


class ProcurementProposal(Base):
    """Post-redistribution procurement order proposal requiring supply_officer approval."""

    __tablename__ = "procurement_proposals"
    __table_args__ = (
        CheckConstraint("recommended_quantity > 0", name="ck_proc_qty_pos"),
        CheckConstraint(
            "status IN ('PROPOSED', 'APPROVED', 'REJECTED', 'EXPIRED')",
            name="ck_proc_status",
        ),
        CheckConstraint("proposal_source IN ('OPTIMIZER', 'HUMAN')", name="ck_proc_source"),
        Index("ix_proc_scenario_status", "scenario_key", "status"),
        Index("ix_proc_fac_med", "facility_id", "medicine_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_key: Mapped[str] = mapped_column(String(16), nullable=False)
    facility_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("facilities.id", ondelete="CASCADE"), nullable=False
    )
    medicine_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("medicines.id", ondelete="CASCADE"), nullable=False
    )
    recommended_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    reorder_point: Mapped[float] = mapped_column(Float, nullable=False)
    target_stock_level: Mapped[float] = mapped_column(Float, nullable=False)
    order_by_date: Mapped[date] = mapped_column(Date, nullable=False)
    urgency: Mapped[str] = mapped_column(String(16), nullable=False)
    estimated_cost: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PROPOSED")
    proposal_source: Mapped[str] = mapped_column(String(16), nullable=False, default="HUMAN")
    expires_on_date: Mapped[date] = mapped_column(Date, nullable=False)
    requested_by_user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    decided_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decision_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    explanation_json: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )
