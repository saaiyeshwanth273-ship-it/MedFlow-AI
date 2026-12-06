"""Live constraint context builder and approval/rejection/completion transfer decisions."""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.db.models import StockBatch, User
from app.domain.config import DEFAULT_DOMAIN_CONFIG
from app.domain.redistribution import TransferCheckContext, validate_transfer_constraints
from app.domain.types import BatchInput
from app.repositories.inventory_repo import InventoryRepository
from app.repositories.proposal_repo import ProposalRepository
from app.schemas.redistribution import TransferProposalResponse
from app.services.analytics_service import AnalyticsService, CachedAnalysis
from app.services.audit_service import record_audit_event
from app.services.serializers import serialize_transfer_proposals


def begin_immediate_write(db: Session) -> None:
    """Acquire an upfront SQLite write lock to serialize concurrent approval races."""
    bind = db.get_bind()
    if bind.dialect.name != "sqlite":
        return
    if db.in_transaction():
        db.commit()
    db.execute(text("BEGIN IMMEDIATE"))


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
    fac_map = {f.id: f for f in loaded.facilities}
    med_map = {m.id: m for m in loaded.medicines}
    if donor_fid not in fac_map or receiver_fid not in fac_map or medicine_id not in med_map:
        raise NotFoundError("Referenced facility or medicine not found.")

    pair_donor, pair_rec = (donor_fid, medicine_id), (receiver_fid, medicine_id)
    if pair_donor not in snap.stockout_risks or pair_rec not in snap.stockout_risks:
        raise ConflictError(
            "Insufficient scenario metadata to validate transfer pair.", code="PAIR_UNAVAILABLE"
        )
    dist_info = loaded.distances.get((donor_fid, receiver_fid))
    if dist_info is None:
        raise ConflictError("No route distance found between facilities.", code="NO_ROUTE")

    extra = quantity if already_reserved_by_this_proposal else 0
    batch_avail = max(0, batch_orm.quantity_on_hand - batch_orm.reserved_quantity) + extra
    donor_usable = snap.stockout_risks[pair_donor].usable_stock + extra
    rec_batches = [
        b for b in loaded.batches if b.facility_id == receiver_fid and b.medicine_id == medicine_id
    ]
    rec_storage_used = sum(
        r.usable_stock for (fid, _mid), r in snap.stockout_risks.items() if fid == receiver_fid
    )
    batch_in = BatchInput(
        batch_orm.id,
        batch_orm.batch_code,
        batch_orm.facility_id,
        batch_orm.medicine_id,
        batch_orm.quantity_on_hand,
        batch_orm.reserved_quantity,
        batch_orm.expiry_date,
        batch_orm.received_date,
    )
    exp_date = expires_on_date if isinstance(expires_on_date, type(loaded.as_of_date)) else None
    return TransferCheckContext(
        donor=fac_map[donor_fid],
        receiver=fac_map[receiver_fid],
        medicine=med_map[medicine_id],
        donor_batch=batch_in,
        donor_batch_available_qty=batch_avail,
        donor_usable_stock=donor_usable,
        donor_safety_stock=snap.stockout_risks[pair_donor].safety_stock,
        donor_remaining_vehicle_capacity=fac_map[donor_fid].vehicle_capacity_units,
        receiver_existing_batches=rec_batches,
        receiver_total_storage_used=rec_storage_used,
        receiver_forecast=snap.forecasts[pair_rec],
        receiver_risk=snap.stockout_risks[pair_rec],
        distance_km=dist_info[0],
        transit_hours=dist_info[1],
        quantity=quantity,
        as_of_date=loaded.as_of_date,
        expires_on_date=exp_date,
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
    prop_repo, inv_repo = ProposalRepository(db), InventoryRepository(db)
    proposal = prop_repo.get_transfer(proposal_id)
    if proposal is None:
        db.rollback()
        raise NotFoundError("Transfer proposal not found.")

    if proposal.proposal_source == "HUMAN" and proposal.requested_by_user_id == actor.id:
        record_audit_event(
            db,
            actor=actor,
            action="SELF_APPROVAL_DENIED",
            resource_type="transfer_proposal",
            resource_id=proposal_id,
            outcome="DENIED",
            detail={"source": proposal.proposal_source},
        )
        db.commit()
        raise AuthorizationError("Self-approval of human-created proposals is forbidden.")

    if proposal.status != "PROPOSED":
        db.rollback()
        raise ConflictError(
            f"Proposal cannot be approved from status '{proposal.status}'.",
            code="INVALID_PROPOSAL_STATE",
        )

    meta = inv_repo.get_metadata(proposal.scenario_key)
    if proposal.expires_on_date < meta.as_of_date:
        prop_repo.cas_transition_transfer(
            proposal_id=proposal.id,
            expected_version=proposal.version,
            expected_status="PROPOSED",
            new_status="EXPIRED",
            decided_by_user_id=actor.id,
            decision_note="Automatically expired past expires_on_date.",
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

    batch_orm = inv_repo.get_batch_by_id(proposal.batch_id)
    if batch_orm is None:
        db.rollback()
        raise ConflictError("Donor batch no longer exists.", code="BATCH_MISSING")

    analytics.invalidate(proposal.scenario_key)
    analysis = analytics.get_analysis(db, proposal.scenario_key)
    ctx = build_live_transfer_context(
        analysis=analysis,
        donor_fid=proposal.from_facility_id,
        receiver_fid=proposal.to_facility_id,
        medicine_id=proposal.medicine_id,
        batch_orm=batch_orm,
        quantity=proposal.quantity,
        already_reserved_by_this_proposal=False,
        expires_on_date=proposal.expires_on_date,
    )
    violations = validate_transfer_constraints(ctx, DEFAULT_DOMAIN_CONFIG)
    if violations:
        record_audit_event(
            db,
            actor=actor,
            action="TRANSFER_APPROVAL_BLOCKED",
            resource_type="transfer_proposal",
            resource_id=proposal.id,
            outcome="DENIED",
            detail={"violations": violations},
        )
        db.commit()
        raise ConflictError(
            f"Approval blocked by live constraint check: {', '.join(violations)}",
            code="CONSTRAINT_VIOLATION",
        )

    prop_repo.cas_reserve_batch_units(
        batch_id=batch_orm.id, expected_version=batch_orm.version, reserve_qty=proposal.quantity
    )
    prop_repo.cas_transition_transfer(
        proposal_id=proposal.id,
        expected_version=proposal.version,
        expected_status="PROPOSED",
        new_status="APPROVED",
        decided_by_user_id=actor.id,
        decision_note=decision_note or "Approved by supply officer.",
    )
    inv_repo.bump_data_version(proposal.scenario_key)
    analytics.invalidate(proposal.scenario_key)
    record_audit_event(
        db,
        actor=actor,
        action="TRANSFER_APPROVED",
        resource_type="transfer_proposal",
        resource_id=proposal.id,
        outcome="SUCCESS",
        detail={"quantity": proposal.quantity, "batch_id": proposal.batch_id},
    )
    db.commit()
    db.refresh(proposal)
    return serialize_transfer_proposals(db, [proposal])[0]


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
    prop_repo, inv_repo = ProposalRepository(db), InventoryRepository(db)
    proposal = prop_repo.get_transfer(proposal_id)
    if proposal is None:
        db.rollback()
        raise NotFoundError("Transfer proposal not found.")

    if proposal.proposal_source == "HUMAN" and proposal.requested_by_user_id == actor.id:
        record_audit_event(
            db,
            actor=actor,
            action="SELF_DECISION_DENIED",
            resource_type="transfer_proposal",
            resource_id=proposal_id,
            outcome="DENIED",
            detail={"action": "reject"},
        )
        db.commit()
        raise AuthorizationError("Cannot reject your own human-created proposal.")

    if proposal.status != "PROPOSED":
        db.rollback()
        raise ConflictError(
            f"Proposal cannot be rejected from status '{proposal.status}'.",
            code="INVALID_PROPOSAL_STATE",
        )

    prop_repo.cas_transition_transfer(
        proposal_id=proposal.id,
        expected_version=proposal.version,
        expected_status="PROPOSED",
        new_status="REJECTED",
        decided_by_user_id=actor.id,
        decision_note=decision_note,
    )
    inv_repo.bump_data_version(proposal.scenario_key)
    analytics.invalidate(proposal.scenario_key)
    record_audit_event(
        db,
        actor=actor,
        action="TRANSFER_REJECTED",
        resource_type="transfer_proposal",
        resource_id=proposal.id,
        outcome="SUCCESS",
        detail={"note": decision_note},
    )
    db.commit()
    db.refresh(proposal)
    return serialize_transfer_proposals(db, [proposal])[0]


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

    analytics.invalidate(proposal.scenario_key)
    analysis = analytics.get_analysis(db, proposal.scenario_key)
    ctx = build_live_transfer_context(
        analysis=analysis,
        donor_fid=proposal.from_facility_id,
        receiver_fid=proposal.to_facility_id,
        medicine_id=proposal.medicine_id,
        batch_orm=batch_orm,
        quantity=proposal.quantity,
        already_reserved_by_this_proposal=True,
    )
    violations = validate_transfer_constraints(ctx, DEFAULT_DOMAIN_CONFIG)
    if violations:
        record_audit_event(
            db,
            actor=actor,
            action="TRANSFER_COMPLETION_BLOCKED",
            resource_type="transfer_proposal",
            resource_id=proposal.id,
            outcome="DENIED",
            detail={"violations": violations},
        )
        db.commit()
        raise ConflictError(
            f"Completion blocked by live constraint check: {', '.join(violations)}",
            code="CONSTRAINT_VIOLATION",
        )

    prop_repo.cas_deduct_reserved_batch_units(
        batch_id=batch_orm.id, expected_version=batch_orm.version, qty=proposal.quantity
    )
    db.add(
        StockBatch(
            scenario_key=proposal.scenario_key,
            batch_code=f"TRF-{proposal.id}-{batch_orm.batch_code}"[:64],
            facility_id=proposal.to_facility_id,
            medicine_id=proposal.medicine_id,
            quantity_on_hand=proposal.quantity,
            reserved_quantity=0,
            expiry_date=batch_orm.expiry_date,
            received_date=analysis.loaded.as_of_date,
        )
    )
    prop_repo.cas_transition_transfer(
        proposal_id=proposal.id,
        expected_version=proposal.version,
        expected_status="APPROVED",
        new_status="COMPLETED",
        decided_by_user_id=actor.id,
        decision_note=decision_note or proposal.decision_note or "Simulated transfer completed.",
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
