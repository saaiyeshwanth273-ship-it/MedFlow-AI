"""Approval and rejection decisions for transfer proposals (re-exports completion)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.db.models import StockBatch, TransferProposal, User
from app.repositories.inventory_repo import InventoryRepository
from app.repositories.proposal_repo import CasTransitionSpec, ProposalRepository
from app.schemas.redistribution import TransferProposalResponse
from app.services.analytics_service import AnalyticsService
from app.services.audit_service import record_audit_event
from app.services.redistribution_completion import complete_transfer_proposal
from app.services.redistribution_context import (
    LiveTransferContextInput,
    ProposalConstraintCheck,
    SelfDecisionCheck,
    assert_not_self_decision,
    begin_immediate_write,
    build_live_transfer_context,
    enforce_proposal_live_constraints,
)
from app.services.serializers import serialize_transfer_proposals

__all__ = [
    "LiveTransferContextInput",
    "approve_transfer_proposal",
    "begin_immediate_write",
    "build_live_transfer_context",
    "complete_transfer_proposal",
    "reject_transfer_proposal",
]


@dataclass(frozen=True)
class _DecisionAuditSpec:
    action: str
    detail: dict[str, object]


def _load_transfer_or_raise(
    db: Session, prop_repo: ProposalRepository, proposal_id: int
) -> TransferProposal:
    proposal = prop_repo.get_transfer(proposal_id)
    if proposal is None:
        db.rollback()
        raise NotFoundError("Transfer proposal not found.")
    return proposal


def _expire_if_past_due(
    db: Session,
    proposal: TransferProposal,
    actor: User,
    analytics: AnalyticsService,
) -> None:
    prop_repo, inv_repo = ProposalRepository(db), InventoryRepository(db)
    meta = inv_repo.get_metadata(proposal.scenario_key)
    if proposal.expires_on_date >= meta.as_of_date:
        return
    prop_repo.cas_transition_transfer(
        CasTransitionSpec(
            proposal_id=proposal.id,
            expected_version=proposal.version,
            expected_status="PROPOSED",
            new_status="EXPIRED",
            decided_by_user_id=actor.id,
            decision_note="Automatically expired past expires_on_date.",
        )
    )
    inv_repo.bump_data_version(proposal.scenario_key)
    analytics.invalidate(proposal.scenario_key)
    record_audit_event(
        db,
        actor=actor,
        action="TRANSFER_EXPIRED",
        resource_type="transfer_proposal",
        resource_id=proposal.id,
        outcome="DENIED",
        detail={"expires": str(proposal.expires_on_date)},
    )
    db.commit()
    raise ConflictError(
        "Proposal has expired and can no longer be approved.", code="PROPOSAL_EXPIRED"
    )


def _commit_and_serialize(
    db: Session,
    proposal: TransferProposal,
    actor: User,
    analytics: AnalyticsService,
    audit: _DecisionAuditSpec,
) -> TransferProposalResponse:
    InventoryRepository(db).bump_data_version(proposal.scenario_key)
    analytics.invalidate(proposal.scenario_key)
    record_audit_event(
        db,
        actor=actor,
        action=audit.action,
        resource_type="transfer_proposal",
        resource_id=proposal.id,
        outcome="SUCCESS",
        detail=audit.detail,
    )
    db.commit()
    db.refresh(proposal)
    return serialize_transfer_proposals(db, [proposal])[0]


def _prepare_proposed_transfer(
    db: Session,
    proposal_id: int,
    actor: User,
    analytics: AnalyticsService,
) -> tuple[TransferProposal, StockBatch]:
    prop_repo, inv_repo = ProposalRepository(db), InventoryRepository(db)
    proposal = _load_transfer_or_raise(db, prop_repo, proposal_id)
    assert_not_self_decision(
        db,
        actor,
        SelfDecisionCheck(
            proposal_source=proposal.proposal_source,
            requested_by_user_id=proposal.requested_by_user_id,
            resource_type="transfer_proposal",
            proposal_id=proposal_id,
            action_label="SELF_APPROVAL_DENIED",
            message="Self-approval of human-created proposals is forbidden.",
        ),
    )
    if proposal.status != "PROPOSED":
        db.rollback()
        raise ConflictError(
            f"Proposal cannot be approved from status '{proposal.status}'.",
            code="INVALID_PROPOSAL_STATE",
        )
    _expire_if_past_due(db, proposal, actor, analytics)
    batch_orm = inv_repo.get_batch_by_id(proposal.batch_id)
    if batch_orm is None:
        db.rollback()
        raise ConflictError("Donor batch no longer exists.", code="BATCH_MISSING")
    return proposal, batch_orm


def _reserve_and_mark_approved(
    prop_repo: ProposalRepository,
    proposal: TransferProposal,
    batch_orm: StockBatch,
    actor: User,
    decision_note: str,
) -> None:
    prop_repo.cas_reserve_batch_units(
        batch_id=batch_orm.id, expected_version=batch_orm.version, reserve_qty=proposal.quantity
    )
    prop_repo.cas_transition_transfer(
        CasTransitionSpec(
            proposal_id=proposal.id,
            expected_version=proposal.version,
            expected_status="PROPOSED",
            new_status="APPROVED",
            decided_by_user_id=actor.id,
            decision_note=decision_note or "Approved by supply officer.",
        )
    )


def approve_transfer_proposal(
    db: Session,
    *,
    proposal_id: int,
    decision_note: str,
    actor: User,
    analytics: AnalyticsService,
) -> TransferProposalResponse:
    """Approve a PROPOSED transfer with non-self-approval, live constraint check, & CAS lock."""
    begin_immediate_write(db)
    proposal, batch_orm = _prepare_proposed_transfer(db, proposal_id, actor, analytics)
    check = ProposalConstraintCheck(
        proposal=proposal,
        batch_orm=batch_orm,
        already_reserved=False,
        audit_action="TRANSFER_APPROVAL_BLOCKED",
        error_prefix="Approval blocked by live constraint check",
    )
    enforce_proposal_live_constraints(db, analytics, actor, check)
    _reserve_and_mark_approved(ProposalRepository(db), proposal, batch_orm, actor, decision_note)
    audit = _DecisionAuditSpec(
        "TRANSFER_APPROVED", {"quantity": proposal.quantity, "batch_id": proposal.batch_id}
    )
    return _commit_and_serialize(db, proposal, actor, analytics, audit)


def reject_transfer_proposal(
    db: Session,
    *,
    proposal_id: int,
    decision_note: str,
    actor: User,
    analytics: AnalyticsService,
) -> TransferProposalResponse:
    """Reject a PROPOSED transfer with non-self-approval check and audit logging."""
    begin_immediate_write(db)
    prop_repo = ProposalRepository(db)
    proposal = _load_transfer_or_raise(db, prop_repo, proposal_id)
    check = SelfDecisionCheck(
        proposal_source=proposal.proposal_source,
        requested_by_user_id=proposal.requested_by_user_id,
        resource_type="transfer_proposal",
        proposal_id=proposal_id,
        action_label="SELF_DECISION_DENIED",
        message="Cannot reject your own human-created proposal.",
    )
    assert_not_self_decision(db, actor, check)
    if proposal.status != "PROPOSED":
        db.rollback()
        raise ConflictError(
            f"Proposal cannot be rejected from status '{proposal.status}'.",
            code="INVALID_PROPOSAL_STATE",
        )
    spec = CasTransitionSpec(
        proposal_id=proposal.id,
        expected_version=proposal.version,
        expected_status="PROPOSED",
        new_status="REJECTED",
        decided_by_user_id=actor.id,
        decision_note=decision_note,
    )
    prop_repo.cas_transition_transfer(spec)
    audit = _DecisionAuditSpec("TRANSFER_REJECTED", {"note": decision_note})
    return _commit_and_serialize(db, proposal, actor, analytics, audit)
