"""Shared locking, live constraint context, and governance helpers for transfer/procurement."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.db.models import StockBatch, TransferProposal, User
from app.domain.config import DEFAULT_DOMAIN_CONFIG
from app.domain.redistribution import TransferCheckContext, validate_transfer_constraints
from app.domain.types import BatchInput, FacilityInput, MedicineInput
from app.services.analytics_service import AnalyticsService, CachedAnalysis
from app.services.audit_service import record_audit_event


@dataclass(frozen=True)
class SelfDecisionCheck:
    """Parameters for enforcing no self-approval/self-rejection on HUMAN proposals."""

    proposal_source: str
    requested_by_user_id: int
    resource_type: str
    proposal_id: int
    action_label: str
    message: str


@dataclass(frozen=True)
class LiveTransferContextInput:
    """Current-DB inputs for assembling a TransferCheckContext."""

    analysis: CachedAnalysis
    donor_fid: int
    receiver_fid: int
    medicine_id: int
    batch_orm: StockBatch
    quantity: int
    already_reserved_by_this_proposal: bool
    expires_on_date: object = None


@dataclass(frozen=True)
class _ViolationAuditContext:
    audit_action: str
    proposal_id: int
    error_prefix: str


@dataclass(frozen=True)
class LiveConstraintCheckRequest:
    """Full parameters for recomputing live analysis and enforcing all 7 transfer checks."""

    scenario_key: str
    donor_fid: int
    receiver_fid: int
    medicine_id: int
    batch_orm: StockBatch
    quantity: int
    already_reserved: bool
    expires_on_date: object
    proposal_id: int
    audit_action: str
    error_prefix: str


@dataclass(frozen=True)
class ProposalConstraintCheck:
    """Parameters for live constraint re-validation of a persisted TransferProposal."""

    proposal: TransferProposal
    batch_orm: StockBatch
    already_reserved: bool
    audit_action: str
    error_prefix: str


def begin_immediate_write(db: Session) -> None:
    """Acquire an upfront SQLite write lock to serialize concurrent approval races."""
    bind = db.get_bind()
    if bind.dialect.name != "sqlite":
        return
    if db.in_transaction():
        db.commit()
    db.execute(text("BEGIN IMMEDIATE"))


def assert_not_self_decision(db: Session, actor: User, check: SelfDecisionCheck) -> None:
    """Block self-approval/self-rejection strictly on HUMAN-created proposals."""
    if check.proposal_source == "HUMAN" and check.requested_by_user_id == actor.id:
        record_audit_event(
            db,
            actor=actor,
            action=check.action_label,
            resource_type=check.resource_type,
            resource_id=check.proposal_id,
            outcome="DENIED",
            detail={"proposal_source": check.proposal_source},
        )
        db.commit()
        raise AuthorizationError(check.message)


def _batch_orm_to_input(batch_orm: StockBatch) -> BatchInput:
    return BatchInput(
        batch_orm.id,
        batch_orm.batch_code,
        batch_orm.facility_id,
        batch_orm.medicine_id,
        batch_orm.quantity_on_hand,
        batch_orm.reserved_quantity,
        batch_orm.expiry_date,
        batch_orm.received_date,
    )


def _resolve_live_route(
    analysis: CachedAnalysis, donor_fid: int, receiver_fid: int, medicine_id: int
) -> tuple[dict[int, FacilityInput], dict[int, MedicineInput], tuple[float, float]]:
    loaded, snap = analysis.loaded, analysis.snapshot
    fac_map = {f.id: f for f in loaded.facilities}
    med_map = {m.id: m for m in loaded.medicines}
    if donor_fid not in fac_map or receiver_fid not in fac_map or medicine_id not in med_map:
        raise NotFoundError("Referenced facility or medicine not found.")
    if (donor_fid, medicine_id) not in snap.stockout_risks or (
        receiver_fid,
        medicine_id,
    ) not in snap.stockout_risks:
        raise ConflictError("Insufficient scenario metadata for pair.", code="PAIR_UNAVAILABLE")
    dist_info = loaded.distances.get((donor_fid, receiver_fid))
    if dist_info is None:
        raise ConflictError("No route distance found between facilities.", code="NO_ROUTE")
    return fac_map, med_map, dist_info


def _receiver_inventory_state(
    analysis: CachedAnalysis, receiver_fid: int, medicine_id: int
) -> tuple[list[BatchInput], int]:
    rec_batches = [
        b
        for b in analysis.loaded.batches
        if b.facility_id == receiver_fid and b.medicine_id == medicine_id
    ]
    rec_store = sum(
        r.usable_stock
        for (fid, _), r in analysis.snapshot.stockout_risks.items()
        if fid == receiver_fid
    )
    return rec_batches, rec_store


def build_live_transfer_context(inp: LiveTransferContextInput) -> TransferCheckContext:
    """Assemble current-DB inputs for live re-validation of all 7 hard constraints."""
    loaded, snap = inp.analysis.loaded, inp.analysis.snapshot
    fac_map, med_map, dist_info = _resolve_live_route(
        inp.analysis, inp.donor_fid, inp.receiver_fid, inp.medicine_id
    )
    pair_d, pair_r = (inp.donor_fid, inp.medicine_id), (inp.receiver_fid, inp.medicine_id)
    extra = inp.quantity if inp.already_reserved_by_this_proposal else 0
    b_avail = max(0, inp.batch_orm.quantity_on_hand - inp.batch_orm.reserved_quantity) + extra
    rec_batches, rec_store = _receiver_inventory_state(
        inp.analysis, inp.receiver_fid, inp.medicine_id
    )
    exp = inp.expires_on_date if isinstance(inp.expires_on_date, type(loaded.as_of_date)) else None
    return TransferCheckContext(
        fac_map[inp.donor_fid],
        fac_map[inp.receiver_fid],
        med_map[inp.medicine_id],
        _batch_orm_to_input(inp.batch_orm),
        b_avail,
        snap.stockout_risks[pair_d].usable_stock + extra,
        snap.stockout_risks[pair_d].safety_stock,
        fac_map[inp.donor_fid].vehicle_capacity_units,
        rec_batches,
        rec_store,
        snap.forecasts[pair_r],
        snap.stockout_risks[pair_r],
        dist_info[0],
        dist_info[1],
        inp.quantity,
        loaded.as_of_date,
        exp,
    )


def _audit_and_raise_violations(
    db: Session,
    actor: User,
    audit_ctx: _ViolationAuditContext,
    violations: list[str],
) -> None:
    record_audit_event(
        db,
        actor=actor,
        action=audit_ctx.audit_action,
        resource_type="transfer_proposal",
        resource_id=audit_ctx.proposal_id,
        outcome="DENIED",
        detail={"violations": violations},
    )
    db.commit()
    raise ConflictError(
        f"{audit_ctx.error_prefix}: {', '.join(violations)}", code="CONSTRAINT_VIOLATION"
    )


def enforce_live_transfer_constraints(
    db: Session,
    analytics: AnalyticsService,
    actor: User,
    req: LiveConstraintCheckRequest,
) -> CachedAnalysis:
    """Recompute live analysis, run all 7 hard transfer checks, and audit+raise 409 if violated."""
    analytics.invalidate(req.scenario_key)
    analysis = analytics.get_analysis(db, req.scenario_key)
    ctx = build_live_transfer_context(
        LiveTransferContextInput(
            analysis=analysis,
            donor_fid=req.donor_fid,
            receiver_fid=req.receiver_fid,
            medicine_id=req.medicine_id,
            batch_orm=req.batch_orm,
            quantity=req.quantity,
            already_reserved_by_this_proposal=req.already_reserved,
            expires_on_date=req.expires_on_date,
        )
    )
    violations = validate_transfer_constraints(ctx, DEFAULT_DOMAIN_CONFIG)
    if violations:
        audit_ctx = _ViolationAuditContext(req.audit_action, req.proposal_id, req.error_prefix)
        _audit_and_raise_violations(db, actor, audit_ctx, violations)
    return analysis


def enforce_proposal_live_constraints(
    db: Session,
    analytics: AnalyticsService,
    actor: User,
    check: ProposalConstraintCheck,
) -> CachedAnalysis:
    """Shorthand live constraint validator operating directly on a TransferProposal ORM row."""
    proposal = check.proposal
    req = LiveConstraintCheckRequest(
        scenario_key=proposal.scenario_key,
        donor_fid=proposal.from_facility_id,
        receiver_fid=proposal.to_facility_id,
        medicine_id=proposal.medicine_id,
        batch_orm=check.batch_orm,
        quantity=proposal.quantity,
        already_reserved=check.already_reserved,
        expires_on_date=None if check.already_reserved else proposal.expires_on_date,
        proposal_id=proposal.id,
        audit_action=check.audit_action,
        error_prefix=check.error_prefix,
    )
    return enforce_live_transfer_constraints(db, analytics, actor, req)
