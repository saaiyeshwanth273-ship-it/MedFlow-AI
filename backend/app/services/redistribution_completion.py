"""Simulated completion execution for APPROVED transfer proposals."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.db.models import StockBatch, TransferProposal, User
from app.repositories.inventory_repo import InventoryRepository
from app.repositories.proposal_repo import CasTransitionSpec, ProposalRepository
from app.schemas.redistribution import TransferProposalResponse
from app.services.analytics_service import AnalyticsService
from app.services.audit_service import record_audit_event
from app.services.redistribution_context import (
    ProposalConstraintCheck,
    begin_immediate_write,
    enforce_proposal_live_constraints,
)
from app.services.serializers import serialize_transfer_proposals


@dataclass(frozen=True)
class _CompletionContext:
    proposal: TransferProposal
    batch_orm: StockBatch
    received_date: date
    decision_note: str


def _create_delivered_batch(
    db: Session, proposal: TransferProposal, batch_orm: StockBatch, received_date: date
) -> None:
    db.add(
        StockBatch(
            scenario_key=proposal.scenario_key,
            batch_code=f"TRF-{proposal.id}-{batch_orm.batch_code}"[:64],
            facility_id=proposal.to_facility_id,
            medicine_id=proposal.medicine_id,
            quantity_on_hand=proposal.quantity,
            reserved_quantity=0,
            expiry_date=batch_orm.expiry_date,
            received_date=received_date,
        )
    )


def _apply_completion_mutations(
    db: Session,
    ctx: _CompletionContext,
    actor: User,
    analytics: AnalyticsService,
) -> TransferProposalResponse:
    prop_repo, inv_repo = ProposalRepository(db), InventoryRepository(db)
    proposal, batch_orm = ctx.proposal, ctx.batch_orm
    prop_repo.cas_deduct_reserved_batch_units(
        batch_id=batch_orm.id, expected_version=batch_orm.version, qty=proposal.quantity
    )
    _create_delivered_batch(db, proposal, batch_orm, ctx.received_date)
    prop_repo.cas_transition_transfer(
        CasTransitionSpec(
            proposal_id=proposal.id,
            expected_version=proposal.version,
            expected_status="APPROVED",
            new_status="COMPLETED",
            decided_by_user_id=actor.id,
            decision_note=ctx.decision_note
            or proposal.decision_note
            or "Simulated transfer completed.",
        )
    )
    inv_repo.bump_data_version(proposal.scenario_key)
    analytics.invalidate(proposal.scenario_key)
    record_audit_event(
        db,
        actor=actor,
        action="TRANSFER_COMPLETED",
        resource_type="transfer_proposal",
        resource_id=proposal.id,
        outcome="SUCCESS",
        detail={"quantity": proposal.quantity, "to_facility_id": proposal.to_facility_id},
    )
    db.commit()
    db.refresh(proposal)
    return serialize_transfer_proposals(db, [proposal])[0]


def _load_approved_transfer_and_batch(
    db: Session, prop_repo: ProposalRepository, inv_repo: InventoryRepository, proposal_id: int
) -> tuple[TransferProposal, StockBatch]:
    proposal = prop_repo.get_transfer(proposal_id)
    if proposal is None:
        db.rollback()
        raise NotFoundError("Transfer proposal not found.")
    if proposal.status != "APPROVED":
        db.rollback()
        raise ConflictError(
            f"Only APPROVED proposals can be completed (current: '{proposal.status}').",
            code="INVALID_PROPOSAL_STATE",
        )
    batch_orm = inv_repo.get_batch_by_id(proposal.batch_id)
    if batch_orm is None:
        db.rollback()
        raise ConflictError("Donor batch no longer exists.", code="BATCH_MISSING")
    return proposal, batch_orm


def complete_transfer_proposal(
    db: Session,
    *,
    proposal_id: int,
    decision_note: str,
    actor: User,
    analytics: AnalyticsService,
) -> TransferProposalResponse:
    """Simulate transfer execution after live re-validation of all 7 hard constraints."""
    begin_immediate_write(db)
    prop_repo, inv_repo = ProposalRepository(db), InventoryRepository(db)
    proposal, batch_orm = _load_approved_transfer_and_batch(db, prop_repo, inv_repo, proposal_id)
    check = ProposalConstraintCheck(
        proposal=proposal,
        batch_orm=batch_orm,
        already_reserved=True,
        audit_action="TRANSFER_COMPLETION_BLOCKED",
        error_prefix="Completion blocked by live constraint check",
    )
    analysis = enforce_proposal_live_constraints(db, analytics, actor, check)
    ctx = _CompletionContext(proposal, batch_orm, analysis.loaded.as_of_date, decision_note)
    return _apply_completion_mutations(db, ctx, actor, analytics)
