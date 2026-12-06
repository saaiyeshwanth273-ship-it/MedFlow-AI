"""Post-redistribution procurement proposal lifecycle service."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.db.models import ProcurementProposal, User
from app.domain.config import DEFAULT_DOMAIN_CONFIG
from app.repositories.inventory_repo import InventoryRepository
from app.repositories.proposal_repo import ProposalRepository
from app.schemas.procurement import CreateProcurementProposalRequest, ProcurementProposalResponse
from app.services.analytics_service import AnalyticsService
from app.services.audit_service import record_audit_event
from app.services.serializers import serialize_evidence_json, serialize_procurement_proposals


def _begin_immediate_write(db: Session) -> None:
    bind = db.get_bind()
    if bind.dialect.name != "sqlite":
        return
    if db.in_transaction():
        db.commit()
    db.execute(text("BEGIN IMMEDIATE"))


def create_procurement_proposal(
    db: Session,
    *,
    req: CreateProcurementProposalRequest,
    actor: User,
    analytics: AnalyticsService,
) -> ProcurementProposalResponse:
    """Persist a HUMAN-created procurement proposal grounded in post-redistribution math."""
    if actor.role == "facility_manager" and actor.facility_id != req.facility_id:
        record_audit_event(
            db,
            actor=actor,
            action="BOLA_DENIED",
            resource_type="procurement_proposal",
            resource_id=f"{req.facility_id}:{req.medicine_id}",
            outcome="DENIED",
            detail={"assigned_facility_id": actor.facility_id},
        )
        db.commit()
        raise AuthorizationError(
            "Facility managers may only request procurement for their facility."
        )

    analysis = analytics.get_analysis(db, req.scenario)
    rec = next(
        (
            r
            for r in analysis.snapshot.procurement_recommendations
            if r.facility_id == req.facility_id and r.medicine_id == req.medicine_id
        ),
        None,
    )
    if rec is None:
        raise NotFoundError(
            "No procurement need exists for this facility-medicine pair after redistribution."
        )

    med = next(m for m in analysis.loaded.medicines if m.id == req.medicine_id)
    qty = req.quantity if req.quantity is not None else rec.recommended_quantity
    est_cost = round(qty * med.unit_cost, 2)
    expires_on = analysis.loaded.as_of_date + timedelta(
        days=DEFAULT_DOMAIN_CONFIG.proposal_max_ttl_days
    )

    row = ProcurementProposal(
        scenario_key=req.scenario,
        facility_id=req.facility_id,
        medicine_id=req.medicine_id,
        recommended_quantity=qty,
        reorder_point=rec.reorder_point,
        target_stock_level=rec.target_stock_level,
        order_by_date=rec.order_by_date,
        urgency=rec.urgency.value,
        estimated_cost=est_cost,
        status="PROPOSED",
        proposal_source="HUMAN",
        expires_on_date=expires_on,
        requested_by_user_id=actor.id,
        explanation_json=serialize_evidence_json(rec.evidence),
    )
    db.add(row)
    db.flush()
    InventoryRepository(db).bump_data_version(req.scenario)
    analytics.invalidate(req.scenario)
    record_audit_event(
        db,
        actor=actor,
        action="PROCUREMENT_PROPOSED",
        resource_type="procurement_proposal",
        resource_id=row.id,
        outcome="SUCCESS",
        detail={"quantity": qty, "facility_id": req.facility_id, "medicine_id": req.medicine_id},
    )
    db.commit()
    return serialize_procurement_proposals(db, [row])[0]


def approve_procurement_proposal(
    db: Session,
    *,
    proposal_id: int,
    decision_note: str,
    actor: User,
    analytics: AnalyticsService,
) -> ProcurementProposalResponse:
    """Approve a procurement proposal (supply_officer only, non-self-approval, optimistic lock)."""
    _begin_immediate_write(db)
    prop_repo = ProposalRepository(db)
    inv_repo = InventoryRepository(db)
    proposal = prop_repo.get_procurement(proposal_id)
    if proposal is None:
        db.rollback()
        raise NotFoundError("Procurement proposal not found.")

    if proposal.proposal_source == "HUMAN" and proposal.requested_by_user_id == actor.id:
        record_audit_event(
            db,
            actor=actor,
            action="SELF_APPROVAL_DENIED",
            resource_type="procurement_proposal",
            resource_id=proposal_id,
            outcome="DENIED",
            detail={"proposal_source": proposal.proposal_source},
        )
        db.commit()
        raise AuthorizationError(
            "Self-approval of human-created procurement proposals is forbidden."
        )

    if proposal.status != "PROPOSED":
        db.rollback()
        raise ConflictError(
            f"Procurement proposal cannot be approved from status '{proposal.status}'.",
            code="INVALID_PROPOSAL_STATE",
        )

    meta = inv_repo.get_metadata(proposal.scenario_key)
    if proposal.expires_on_date < meta.as_of_date:
        prop_repo.cas_transition_procurement(
            proposal_id=proposal.id,
            expected_version=proposal.version,
            expected_status="PROPOSED",
            new_status="EXPIRED",
            decided_by_user_id=actor.id,
            decision_note="Automatically expired past expires_on_date.",
        )
        db.commit()
        raise ConflictError("Procurement proposal has expired.", code="PROPOSAL_EXPIRED")

    prop_repo.cas_transition_procurement(
        proposal_id=proposal.id,
        expected_version=proposal.version,
        expected_status="PROPOSED",
        new_status="APPROVED",
        decided_by_user_id=actor.id,
        decision_note=decision_note or "Approved by supply officer.",
    )
    lt_row = inv_repo.get_lead_time_row(
        proposal.scenario_key, proposal.facility_id, proposal.medicine_id
    )
    if lt_row is not None:
        lt_row.on_order_quantity += proposal.recommended_quantity
        lt_row.expected_delivery_date = meta.as_of_date + timedelta(
            days=max(1, int(round(lt_row.mean_lead_time_days)))
        )

    inv_repo.bump_data_version(proposal.scenario_key)
    analytics.invalidate(proposal.scenario_key)
    record_audit_event(
        db,
        actor=actor,
        action="PROCUREMENT_APPROVED",
        resource_type="procurement_proposal",
        resource_id=proposal.id,
        outcome="SUCCESS",
        detail={"quantity": proposal.recommended_quantity},
    )
    db.commit()
    db.refresh(proposal)
    return serialize_procurement_proposals(db, [proposal])[0]


def reject_procurement_proposal(
    db: Session,
    *,
    proposal_id: int,
    decision_note: str,
    actor: User,
    analytics: AnalyticsService,
) -> ProcurementProposalResponse:
    """Reject a procurement proposal with mandatory note and non-self-approval check."""
    _begin_immediate_write(db)
    prop_repo = ProposalRepository(db)
    inv_repo = InventoryRepository(db)
    proposal = prop_repo.get_procurement(proposal_id)
    if proposal is None:
        db.rollback()
        raise NotFoundError("Procurement proposal not found.")

    if proposal.proposal_source == "HUMAN" and proposal.requested_by_user_id == actor.id:
        record_audit_event(
            db,
            actor=actor,
            action="SELF_DECISION_DENIED",
            resource_type="procurement_proposal",
            resource_id=proposal_id,
            outcome="DENIED",
            detail={"action": "reject"},
        )
        db.commit()
        raise AuthorizationError("Cannot reject your own human-created proposal.")

    if proposal.status != "PROPOSED":
        db.rollback()
        raise ConflictError(
            f"Procurement proposal cannot be rejected from status '{proposal.status}'.",
            code="INVALID_PROPOSAL_STATE",
        )

    prop_repo.cas_transition_procurement(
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
        action="PROCUREMENT_REJECTED",
        resource_type="procurement_proposal",
        resource_id=proposal.id,
        outcome="SUCCESS",
        detail={"note": decision_note},
    )
    db.commit()
    db.refresh(proposal)
    return serialize_procurement_proposals(db, [proposal])[0]
