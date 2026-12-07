"""Redistribution proposal generation (deduplicated) and human proposal creation."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.db.models import StockBatch, TransferProposal, User
from app.domain.config import DEFAULT_DOMAIN_CONFIG
from app.domain.redistribution import validate_transfer_constraints
from app.domain.types import TransferCandidate
from app.repositories.inventory_repo import InventoryRepository
from app.repositories.proposal_repo import ProposalRepository
from app.repositories.user_repo import UserRepository
from app.schemas.redistribution import (
    CreateHumanTransferRequest,
    GenerateProposalsResponse,
    TransferProposalResponse,
)
from app.services.analytics_service import AnalyticsService
from app.services.audit_service import record_audit_event
from app.services.redistribution_decisions import (
    LiveTransferContextInput,
    approve_transfer_proposal,
    build_live_transfer_context,
    complete_transfer_proposal,
    reject_transfer_proposal,
)
from app.services.redistribution_human import build_human_proposal_row
from app.services.serializers import serialize_evidence_json, serialize_transfer_proposals

__all__ = [
    "approve_transfer_proposal",
    "complete_transfer_proposal",
    "create_human_transfer_proposal",
    "generate_optimizer_proposals",
    "reject_transfer_proposal",
]


@dataclass(frozen=True)
class _PersistCandidatesInput:
    scenario_key: str
    candidates: list[TransferCandidate]
    actor: User
    system_actor_id: int
    existing_keys: set[tuple[int, int, int, int]]


@dataclass(frozen=True)
class _GeneratedProposalsSummary:
    scenario_key: str
    created_rows: list[TransferProposal]
    skipped: int
    expired_swept: int


def _candidate_to_orm(
    scenario_key: str, cand: TransferCandidate, system_actor_id: int
) -> TransferProposal:
    return TransferProposal(
        scenario_key=scenario_key,
        from_facility_id=cand.from_facility_id,
        to_facility_id=cand.to_facility_id,
        medicine_id=cand.medicine_id,
        batch_id=cand.batch_id,
        quantity=cand.quantity,
        distance_km=cand.distance_km,
        eta_hours=cand.eta_hours,
        remaining_shelf_life_on_arrival_days=cand.remaining_shelf_life_on_arrival_days,
        estimated_cost=cand.estimated_cost,
        risk_before=cand.risk_before.value,
        risk_after=cand.risk_after.value,
        stockout_prob_before=cand.stockout_prob_before,
        stockout_prob_after=cand.stockout_prob_after,
        expiry_units_rescued=cand.expiry_units_rescued,
        status="PROPOSED",
        proposal_source="OPTIMIZER",
        expires_on_date=cand.expires_on_date,
        requested_by_user_id=system_actor_id,
        explanation_json=serialize_evidence_json(cand.evidence),
    )


def _persist_new_candidates(
    db: Session,
    inp: _PersistCandidatesInput,
) -> tuple[list[TransferProposal], int]:
    created_rows: list[TransferProposal] = []
    skipped = 0
    for cand in inp.candidates:
        if inp.actor.role == "facility_manager" and inp.actor.facility_id not in (
            cand.from_facility_id,
            cand.to_facility_id,
        ):
            continue
        key = (cand.from_facility_id, cand.to_facility_id, cand.medicine_id, cand.batch_id)
        if key in inp.existing_keys:
            skipped += 1
            continue
        inp.existing_keys.add(key)
        row = _candidate_to_orm(inp.scenario_key, cand, inp.system_actor_id)
        db.add(row)
        created_rows.append(row)
    return created_rows, skipped


def _finalize_generated_proposals(
    db: Session,
    analytics: AnalyticsService,
    actor: User,
    summary: _GeneratedProposalsSummary,
) -> GenerateProposalsResponse:
    db.flush()
    if summary.created_rows or summary.expired_swept:
        InventoryRepository(db).bump_data_version(summary.scenario_key)
        analytics.invalidate(summary.scenario_key)
    record_audit_event(
        db,
        actor=actor,
        action="TRANSFER_GENERATE",
        resource_type="transfer_proposal",
        resource_id=summary.scenario_key,
        outcome="SUCCESS",
        detail={
            "created": len(summary.created_rows),
            "skipped": summary.skipped,
            "expired": summary.expired_swept,
        },
    )
    db.commit()
    return GenerateProposalsResponse(
        created_count=len(summary.created_rows),
        skipped_duplicates=summary.skipped,
        expired_swept=summary.expired_swept,
        proposals=serialize_transfer_proposals(db, summary.created_rows),
    )


def generate_optimizer_proposals(
    db: Session,
    *,
    scenario_key: str,
    actor: User,
    analytics: AnalyticsService,
) -> GenerateProposalsResponse:
    """Run optimizer, deduplicate against active proposals, and attribute to system_optimizer."""
    inv_repo, prop_repo = InventoryRepository(db), ProposalRepository(db)
    expired_swept = prop_repo.sweep_expired_transfers(
        scenario_key, inv_repo.get_metadata(scenario_key).as_of_date
    )
    analysis = analytics.get_analysis(db, scenario_key)
    system_actor = UserRepository(db).get_system_actor()
    if system_actor is None:
        raise ConflictError(
            "System optimizer actor is missing; re-run seed.", code="SYSTEM_MISSING"
        )
    persist_inp = _PersistCandidatesInput(
        scenario_key=scenario_key,
        candidates=analysis.snapshot.transfer_candidates,
        actor=actor,
        system_actor_id=system_actor.id,
        existing_keys=prop_repo.active_transfer_keys(scenario_key),
    )
    created_rows, skipped = _persist_new_candidates(db, persist_inp)
    summary = _GeneratedProposalsSummary(scenario_key, created_rows, skipped, expired_swept)
    return _finalize_generated_proposals(db, analytics, actor, summary)


def _check_human_transfer_bola(db: Session, req: CreateHumanTransferRequest, actor: User) -> None:
    if actor.role == "facility_manager" and actor.facility_id not in (
        req.from_facility_id,
        req.to_facility_id,
    ):
        record_audit_event(
            db,
            actor=actor,
            action="BOLA_DENIED",
            resource_type="transfer_proposal",
            resource_id=f"{req.from_facility_id}->{req.to_facility_id}",
            outcome="DENIED",
            detail={"assigned_facility_id": actor.facility_id},
        )
        db.commit()
        raise AuthorizationError("Facility managers may only create proposals for their facility.")


def _fetch_verified_donor_batch(
    inv_repo: InventoryRepository, req: CreateHumanTransferRequest
) -> StockBatch:
    batch_orm = inv_repo.get_batch_by_id(req.batch_id)
    if (
        batch_orm is None
        or batch_orm.scenario_key != req.scenario
        or batch_orm.facility_id != req.from_facility_id
        or batch_orm.medicine_id != req.medicine_id
    ):
        raise NotFoundError(
            "Specified donor stock batch does not exist for this facility/medicine."
        )
    return batch_orm


def _persist_and_audit_human_proposal(
    db: Session,
    analytics: AnalyticsService,
    scenario: str,
    actor: User,
    row: TransferProposal,
) -> TransferProposalResponse:
    db.add(row)
    db.flush()
    InventoryRepository(db).bump_data_version(scenario)
    analytics.invalidate(scenario)
    record_audit_event(
        db,
        actor=actor,
        action="TRANSFER_PROPOSED_HUMAN",
        resource_type="transfer_proposal",
        resource_id=row.id,
        outcome="SUCCESS",
        detail={"quantity": row.quantity, "batch_id": row.batch_id},
    )
    db.commit()
    return serialize_transfer_proposals(db, [row])[0]


def create_human_transfer_proposal(
    db: Session,
    *,
    req: CreateHumanTransferRequest,
    actor: User,
    analytics: AnalyticsService,
) -> TransferProposalResponse:
    """Create a HUMAN-sourced transfer proposal subject to BOLA, constraints, & no self-approval."""
    _check_human_transfer_bola(db, req, actor)
    inv_repo = InventoryRepository(db)
    batch_orm = _fetch_verified_donor_batch(inv_repo, req)
    analytics.invalidate(req.scenario)
    analysis = analytics.get_analysis(db, req.scenario)
    ctx = build_live_transfer_context(
        LiveTransferContextInput(
            analysis=analysis,
            donor_fid=req.from_facility_id,
            receiver_fid=req.to_facility_id,
            medicine_id=req.medicine_id,
            batch_orm=batch_orm,
            quantity=req.quantity,
            already_reserved_by_this_proposal=False,
        )
    )
    violations = validate_transfer_constraints(ctx, DEFAULT_DOMAIN_CONFIG)
    if violations:
        raise ConflictError(
            f"Transfer violates hard constraints: {', '.join(violations)}",
            code="CONSTRAINT_VIOLATION",
        )
    row = build_human_proposal_row(req, actor, analysis, batch_orm, ctx)
    return _persist_and_audit_human_proposal(db, analytics, req.scenario, actor, row)
