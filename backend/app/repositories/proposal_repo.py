"""Proposal repository supporting deduplication, expiry sweeps, and optimistic locking."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any, cast

from sqlalchemy import CursorResult, desc, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.db.models import ProcurementProposal, StockBatch, TransferProposal


class ProposalRepository:
    """Data-access layer for TransferProposal and ProcurementProposal lifecycles."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def sweep_expired_transfers(self, scenario_key: str, as_of_date: date) -> int:
        """Mark stale PROPOSED transfers whose expires_on_date < as_of_date as EXPIRED."""
        stmt = (
            update(TransferProposal)
            .where(
                TransferProposal.scenario_key == scenario_key,
                TransferProposal.status == "PROPOSED",
                TransferProposal.expires_on_date < as_of_date,
            )
            .values(status="EXPIRED", updated_at_utc=datetime.now(UTC))
        )
        res = cast(CursorResult[Any], self._db.execute(stmt))
        self._db.flush()
        return int(res.rowcount or 0)

    def sweep_expired_procurements(self, scenario_key: str, as_of_date: date) -> int:
        """Mark stale PROPOSED procurement orders whose expires_on_date < as_of_date as EXPIRED."""
        stmt = (
            update(ProcurementProposal)
            .where(
                ProcurementProposal.scenario_key == scenario_key,
                ProcurementProposal.status == "PROPOSED",
                ProcurementProposal.expires_on_date < as_of_date,
            )
            .values(status="EXPIRED", updated_at_utc=datetime.now(UTC))
        )
        res = cast(CursorResult[Any], self._db.execute(stmt))
        self._db.flush()
        return int(res.rowcount or 0)

    def active_transfer_keys(self, scenario_key: str) -> set[tuple[int, int, int, int]]:
        """Return active (from_fid, to_fid, med_id, batch_id) keys to deduplicate generates."""
        stmt = select(
            TransferProposal.from_facility_id,
            TransferProposal.to_facility_id,
            TransferProposal.medicine_id,
            TransferProposal.batch_id,
        ).where(
            TransferProposal.scenario_key == scenario_key,
            TransferProposal.status.in_(["PROPOSED", "APPROVED"]),
        )
        return {(int(a), int(b), int(c), int(d)) for a, b, c, d in self._db.execute(stmt).all()}

    def get_transfer(self, proposal_id: int) -> TransferProposal | None:
        """Fetch a TransferProposal by primary key."""
        return self._db.get(TransferProposal, proposal_id)

    def list_transfers(
        self,
        *,
        scenario_key: str,
        page: int,
        page_size: int,
        status: str | None = None,
        facility_id: int | None = None,
        medicine_id: int | None = None,
    ) -> tuple[list[TransferProposal], int]:
        """Paginated list of transfer proposals ordered newest-first."""
        stmt = select(TransferProposal).where(TransferProposal.scenario_key == scenario_key)
        count_stmt = (
            select(func.count())
            .select_from(TransferProposal)
            .where(TransferProposal.scenario_key == scenario_key)
        )
        if status:
            stmt = stmt.where(TransferProposal.status == status)
            count_stmt = count_stmt.where(TransferProposal.status == status)
        if facility_id is not None:
            cond = or_(
                TransferProposal.from_facility_id == facility_id,
                TransferProposal.to_facility_id == facility_id,
            )
            stmt = stmt.where(cond)
            count_stmt = count_stmt.where(cond)
        if medicine_id is not None:
            stmt = stmt.where(TransferProposal.medicine_id == medicine_id)
            count_stmt = count_stmt.where(TransferProposal.medicine_id == medicine_id)

        total = int(self._db.execute(count_stmt).scalar_one())
        rows = (
            self._db.execute(
                stmt.order_by(desc(TransferProposal.id))
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return list(rows), total

    def cas_transition_transfer(
        self,
        *,
        proposal_id: int,
        expected_version: int,
        expected_status: str,
        new_status: str,
        decided_by_user_id: int,
        decision_note: str | None,
    ) -> None:
        """Compare-and-swap transfer state transition guarding against concurrent races."""
        stmt = (
            update(TransferProposal)
            .where(
                TransferProposal.id == proposal_id,
                TransferProposal.version == expected_version,
                TransferProposal.status == expected_status,
            )
            .values(
                status=new_status,
                decided_by_user_id=decided_by_user_id,
                decision_note=decision_note,
                version=expected_version + 1,
                updated_at_utc=datetime.now(UTC),
            )
        )
        res = cast(CursorResult[Any], self._db.execute(stmt))
        if int(res.rowcount or 0) != 1:
            raise ConflictError(
                "Proposal was modified concurrently or is no longer in the expected state.",
                code="OPTIMISTIC_LOCK_CONFLICT",
            )

    def cas_reserve_batch_units(
        self, *, batch_id: int, expected_version: int, reserve_qty: int
    ) -> None:
        """Atomically reserve donor batch units with optimistic locking & capacity guard."""
        stmt = (
            update(StockBatch)
            .where(
                StockBatch.id == batch_id,
                StockBatch.version == expected_version,
                (StockBatch.quantity_on_hand - StockBatch.reserved_quantity) >= reserve_qty,
            )
            .values(
                reserved_quantity=StockBatch.reserved_quantity + reserve_qty,
                version=expected_version + 1,
            )
        )
        res = cast(CursorResult[Any], self._db.execute(stmt))
        if int(res.rowcount or 0) != 1:
            raise ConflictError(
                "Donor stock batch changed concurrently or lacks unreserved units.",
                code="BATCH_ALLOCATION_CONFLICT",
            )

    def cas_deduct_reserved_batch_units(
        self, *, batch_id: int, expected_version: int, qty: int
    ) -> None:
        """Atomically deduct previously reserved units upon simulated transfer completion."""
        stmt = (
            update(StockBatch)
            .where(
                StockBatch.id == batch_id,
                StockBatch.version == expected_version,
                StockBatch.reserved_quantity >= qty,
                StockBatch.quantity_on_hand >= qty,
            )
            .values(
                quantity_on_hand=StockBatch.quantity_on_hand - qty,
                reserved_quantity=StockBatch.reserved_quantity - qty,
                version=expected_version + 1,
            )
        )
        res = cast(CursorResult[Any], self._db.execute(stmt))
        if int(res.rowcount or 0) != 1:
            raise ConflictError(
                "Donor stock batch changed concurrently during completion.",
                code="BATCH_COMPLETION_CONFLICT",
            )

    def get_procurement(self, proposal_id: int) -> ProcurementProposal | None:
        """Fetch a ProcurementProposal by primary key."""
        return self._db.get(ProcurementProposal, proposal_id)

    def list_procurements(
        self,
        *,
        scenario_key: str,
        page: int,
        page_size: int,
        status: str | None = None,
        facility_id: int | None = None,
    ) -> tuple[list[ProcurementProposal], int]:
        """Paginated list of procurement proposals ordered newest-first."""
        stmt = select(ProcurementProposal).where(ProcurementProposal.scenario_key == scenario_key)
        count_stmt = (
            select(func.count())
            .select_from(ProcurementProposal)
            .where(ProcurementProposal.scenario_key == scenario_key)
        )
        if status:
            stmt = stmt.where(ProcurementProposal.status == status)
            count_stmt = count_stmt.where(ProcurementProposal.status == status)
        if facility_id is not None:
            stmt = stmt.where(ProcurementProposal.facility_id == facility_id)
            count_stmt = count_stmt.where(ProcurementProposal.facility_id == facility_id)

        total = int(self._db.execute(count_stmt).scalar_one())
        rows = (
            self._db.execute(
                stmt.order_by(desc(ProcurementProposal.id))
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return list(rows), total

    def cas_transition_procurement(
        self,
        *,
        proposal_id: int,
        expected_version: int,
        expected_status: str,
        new_status: str,
        decided_by_user_id: int,
        decision_note: str | None,
    ) -> None:
        """Compare-and-swap procurement state transition with optimistic lock."""
        stmt = (
            update(ProcurementProposal)
            .where(
                ProcurementProposal.id == proposal_id,
                ProcurementProposal.version == expected_version,
                ProcurementProposal.status == expected_status,
            )
            .values(
                status=new_status,
                decided_by_user_id=decided_by_user_id,
                decision_note=decision_note,
                version=expected_version + 1,
                updated_at_utc=datetime.now(UTC),
            )
        )
        res = cast(CursorResult[Any], self._db.execute(stmt))
        if int(res.rowcount or 0) != 1:
            raise ConflictError(
                "Procurement proposal was modified concurrently or already decided.",
                code="OPTIMISTIC_LOCK_CONFLICT",
            )
