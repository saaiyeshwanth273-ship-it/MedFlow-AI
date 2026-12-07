"""Shared locking, live constraint context, and governance helpers for transfer/procurement."""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.db.models import StockBatch, TransferProposal, User
from app.domain.config import DEFAULT_DOMAIN_CONFIG
from app.domain.redistribution import TransferCheckContext, validate_transfer_constraints
from app.domain.types import BatchInput, FacilityInput, MedicineInput
from app.services.analytics_service import AnalyticsService, CachedAnalysis
from app.services.audit_service import record_audit_event


def begin_immediate_write(db: Session) -> None:
    """Acquire an upfront SQLite write lock to serialize concurrent approval races."""
    bind = db.get_bind()
    if bind.dialect.name != "sqlite":
        return
    if db.in_transaction():
        db.commit()
    db.execute(text("BEGIN IMMEDIATE"))


def assert_not_self_decision(
    db: Session,
    *,
    proposal_source: str,
    requested_by_user_id: int,
    actor: User,
    resource_type: str,
    proposal_id: int,
    action_label: str,
    message: str,
) -> None:
    """Block self-approval/self-rejection strictly on HUMAN-created proposals."""
    if proposal_source == "HUMAN" and requested_by_user_id == actor.id:
        record_audit_event(
            db,
            actor=actor,
            action=action_label,
            resource_type=resource_type,
            resource_id=proposal_id,
            outcome="DENIED",
            detail={"proposal_source": proposal_source},
        )
        db.commit()
        raise AuthorizationError(message)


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


def build_live_transfer_context(
    *,
    analysis: CachedAnalysis,
    donor_fid: int,
    receiver_fid: int,
    medicine_id: int,
    batch_orm: StockBatch,
    quantity: int,
    already_reserved_by_this_proposal: bool,
    expires_on_date: object = None,
) -> TransferCheckContext:
    """Assemble current-DB inputs for live re-validation of all 7 hard constraints."""
    loaded, snap = analysis.loaded, analysis.snapshot
    fac_map, med_map, dist_info = _resolve_live_route(
        analysis, donor_fid, receiver_fid, medicine_id
    )
    pair_d, pair_r = (donor_fid, medicine_id), (receiver_fid, medicine_id)
    extra = quantity if already_reserved_by_this_proposal else 0
    b_avail = max(0, batch_orm.quantity_on_hand - batch_orm.reserved_quantity) + extra
    rec_batches, rec_store = _receiver_inventory_state(analysis, receiver_fid, medicine_id)
    exp = expires_on_date if isinstance(expires_on_date, type(loaded.as_of_date)) else None
    return TransferCheckContext(
        fac_map[donor_fid],
        fac_map[receiver_fid],
        med_map[medicine_id],
        _batch_orm_to_input(batch_orm),
        b_avail,
        snap.stockout_risks[pair_d].usable_stock + extra,
        snap.stockout_risks[pair_d].safety_stock,
        fac_map[donor_fid].vehicle_capacity_units,
        rec_batches,
        rec_store,
        snap.forecasts[pair_r],
        snap.stockout_risks[pair_r],
        dist_info[0],
        dist_info[1],
        quantity,
        loaded.as_of_date,
        exp,
    )


def _audit_and_raise_violations(
    db: Session,
    actor: User,
    audit_action: str,
    proposal_id: int,
    violations: list[str],
    error_prefix: str,
) -> None:
    record_audit_event(
        db,
        actor=actor,
        action=audit_action,
        resource_type="transfer_proposal",
        resource_id=proposal_id,
        outcome="DENIED",
        detail={"violations": violations},
    )
    db.commit()
    raise ConflictError(f"{error_prefix}: {', '.join(violations)}", code="CONSTRAINT_VIOLATION")


def enforce_live_transfer_constraints(
    db: Session,
    *,
    analytics: AnalyticsService,
    scenario_key: str,
    donor_fid: int,
    receiver_fid: int,
    medicine_id: int,
    batch_orm: StockBatch,
    quantity: int,
    already_reserved: bool,
    expires_on_date: object,
    actor: User,
    proposal_id: int,
    audit_action: str,
    error_prefix: str,
) -> CachedAnalysis:
    """Recompute live analysis, run all 7 hard transfer checks, and audit+raise 409 if violated."""
    analytics.invalidate(scenario_key)
    analysis = analytics.get_analysis(db, scenario_key)
    ctx = build_live_transfer_context(
        analysis=analysis,
        donor_fid=donor_fid,
        receiver_fid=receiver_fid,
        medicine_id=medicine_id,
        batch_orm=batch_orm,
        quantity=quantity,
        already_reserved_by_this_proposal=already_reserved,
        expires_on_date=expires_on_date,
    )
    violations = validate_transfer_constraints(ctx, DEFAULT_DOMAIN_CONFIG)
    if violations:
        _audit_and_raise_violations(db, actor, audit_action, proposal_id, violations, error_prefix)
    return analysis


def enforce_proposal_live_constraints(
    db: Session,
    *,
    proposal: TransferProposal,
    batch_orm: StockBatch,
    actor: User,
    analytics: AnalyticsService,
    already_reserved: bool,
    audit_action: str,
    error_prefix: str,
) -> CachedAnalysis:
    """Shorthand live constraint validator operating directly on a TransferProposal ORM row."""
    return enforce_live_transfer_constraints(
        db,
        analytics=analytics,
        scenario_key=proposal.scenario_key,
        donor_fid=proposal.from_facility_id,
        receiver_fid=proposal.to_facility_id,
        medicine_id=proposal.medicine_id,
        batch_orm=batch_orm,
        quantity=proposal.quantity,
        already_reserved=already_reserved,
        expires_on_date=None if already_reserved else proposal.expires_on_date,
        actor=actor,
        proposal_id=proposal.id,
        audit_action=audit_action,
        error_prefix=error_prefix,
    )
