"""Post-redistribution procurement proposal lifecycle service."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.db.models import ProcurementProposal, User
from app.domain.config import DEFAULT_DOMAIN_CONFIG
from app.repositories.inventory_repo import InventoryRepository
from app.repositories.proposal_repo import CasTransitionSpec, ProposalRepository
from app.schemas.procurement import CreateProcurementProposalRequest, ProcurementProposalResponse
from app.services.analytics_service import AnalyticsService, CachedAnalysis
from app.services.audit_service import record_audit_event
from app.services.redistribution_context import (
    SelfDecisionCheck,
    assert_not_self_decision,
    begin_immediate_write,
)
from app.services.serializers import serialize_evidence_json, serialize_procurement_proposals


@dataclass(frozen=True)
class _DecisionLoadSpec:
    proposal_id: int
    self_action: str
    self_msg: str
    verb: str


@dataclass(frozen=True)
class _DecisionAuditSpec:
    action: str
    detail: dict[str, object]


def _check_procurement_bola(
    db: Session, req: CreateProcurementProposalRequest, actor: User
) -> None:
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


def _build_procurement_row(
    req: CreateProcurementProposalRequest,
    actor: User,
    analysis: CachedAnalysis,
) -> ProcurementProposal:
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
    expires = analysis.loaded.as_of_date + timedelta(
        days=DEFAULT_DOMAIN_CONFIG.proposal_max_ttl_days
    )
    return ProcurementProposal(
        scenario_key=req.scenario,
        facility_id=req.facility_id,
        medicine_id=req.medicine_id,
        recommended_quantity=qty,
        reorder_point=rec.reorder_point,
        target_stock_level=rec.target_stock_level,
        order_by_date=rec.order_by_date,
        urgency=rec.urgency.value,
        estimated_cost=round(qty * med.unit_cost, 2),
        status="PROPOSED",
        proposal_source="HUMAN",
        expires_on_date=expires,
        requested_by_user_id=actor.id,
        explanation_json=serialize_evidence_json(rec.evidence),
    )


def create_procurement_proposal(
    db: Session,
    *,
    req: CreateProcurementProposalRequest,
    actor: User,
    analytics: AnalyticsService,
) -> ProcurementProposalResponse:
    """Persist a HUMAN-created procurement proposal grounded in post-redistribution math."""
    _check_procurement_bola(db, req, actor)
    analysis = analytics.get_analysis(db, req.scenario)
    row = _build_procurement_row(req, actor, analysis)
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
        detail={
            "quantity": row.recommended_quantity,
            "facility_id": req.facility_id,
            "medicine_id": req.medicine_id,
        },
    )
    db.commit()
    return serialize_procurement_proposals(db, [row])[0]


def _load_proposed_procurement(
    db: Session,
    prop_repo: ProposalRepository,
    actor: User,
    spec: _DecisionLoadSpec,
) -> ProcurementProposal:
    proposal = prop_repo.get_procurement(spec.proposal_id)
    if proposal is None:
        db.rollback()
        raise NotFoundError("Procurement proposal not found.")
    assert_not_self_decision(
        db,
        actor,
        SelfDecisionCheck(
            proposal_source=proposal.proposal_source,
            requested_by_user_id=proposal.requested_by_user_id,
            resource_type="procurement_proposal",
            proposal_id=spec.proposal_id,
            action_label=spec.self_action,
            message=spec.self_msg,
        ),
    )
    if proposal.status != "PROPOSED":
        db.rollback()
        raise ConflictError(
            f"Procurement proposal cannot be {spec.verb} from status '{proposal.status}'.",
            code="INVALID_PROPOSAL_STATE",
        )
    return proposal


def _commit_procurement_decision(
    db: Session,
    proposal: ProcurementProposal,
    analytics: AnalyticsService,
    actor: User,
    audit: _DecisionAuditSpec,
) -> ProcurementProposalResponse:
    InventoryRepository(db).bump_data_version(proposal.scenario_key)
    analytics.invalidate(proposal.scenario_key)
    record_audit_event(
        db,
        actor=actor,
        action=audit.action,
        resource_type="procurement_proposal",
        resource_id=proposal.id,
        outcome="SUCCESS",
        detail=audit.detail,
    )
    db.commit()
    db.refresh(proposal)
    return serialize_procurement_proposals(db, [proposal])[0]


def _expire_procurement_if_past_due(
    db: Session,
    proposal: ProcurementProposal,
    prop_repo: ProposalRepository,
    as_of_date: date,
    actor: User,
) -> None:
    if proposal.expires_on_date < as_of_date:
        prop_repo.cas_transition_procurement(
            CasTransitionSpec(
                proposal_id=proposal.id,
                expected_version=proposal.version,
                expected_status="PROPOSED",
                new_status="EXPIRED",
                decided_by_user_id=actor.id,
                decision_note="Automatically expired past expires_on_date.",
            )
        )
        db.commit()
        raise ConflictError("Procurement proposal has expired.", code="PROPOSAL_EXPIRED")


def _apply_approved_on_order(
    inv_repo: InventoryRepository, proposal: ProcurementProposal, as_of_date: date
) -> None:
    lt_row = inv_repo.get_lead_time_row(
        proposal.scenario_key, proposal.facility_id, proposal.medicine_id
    )
    if lt_row is not None:
        lt_row.on_order_quantity += proposal.recommended_quantity
        lt_row.expected_delivery_date = as_of_date + timedelta(
            days=max(1, int(round(lt_row.mean_lead_time_days)))
        )


def approve_procurement_proposal(
    db: Session,
    *,
    proposal_id: int,
    decision_note: str,
    actor: User,
    analytics: AnalyticsService,
) -> ProcurementProposalResponse:
    """Approve a procurement proposal (supply_officer only, non-self-approval, optimistic lock)."""
    begin_immediate_write(db)
    prop_repo, inv_repo = ProposalRepository(db), InventoryRepository(db)
    spec = _DecisionLoadSpec(
        proposal_id,
        "SELF_APPROVAL_DENIED",
        "Self-approval of human-created procurement proposals is forbidden.",
        "approved",
    )
    proposal = _load_proposed_procurement(db, prop_repo, actor, spec)
    meta = inv_repo.get_metadata(proposal.scenario_key)
    _expire_procurement_if_past_due(db, proposal, prop_repo, meta.as_of_date, actor)
    prop_repo.cas_transition_procurement(
        CasTransitionSpec(
            proposal_id=proposal.id,
            expected_version=proposal.version,
            expected_status="PROPOSED",
            new_status="APPROVED",
            decided_by_user_id=actor.id,
            decision_note=decision_note or "Approved by supply officer.",
        )
    )
    _apply_approved_on_order(inv_repo, proposal, meta.as_of_date)
    audit = _DecisionAuditSpec("PROCUREMENT_APPROVED", {"quantity": proposal.recommended_quantity})
    return _commit_procurement_decision(db, proposal, analytics, actor, audit)


def reject_procurement_proposal(
    db: Session,
    *,
    proposal_id: int,
    decision_note: str,
    actor: User,
    analytics: AnalyticsService,
) -> ProcurementProposalResponse:
    """Reject a procurement proposal with mandatory note and non-self-approval check."""
    begin_immediate_write(db)
    prop_repo = ProposalRepository(db)
    spec = _DecisionLoadSpec(
        proposal_id,
        "SELF_DECISION_DENIED",
        "Cannot reject your own human-created proposal.",
        "rejected",
    )
    proposal = _load_proposed_procurement(db, prop_repo, actor, spec)
    prop_repo.cas_transition_procurement(
        CasTransitionSpec(
            proposal_id=proposal.id,
            expected_version=proposal.version,
            expected_status="PROPOSED",
            new_status="REJECTED",
            decided_by_user_id=actor.id,
            decision_note=decision_note,
        )
    )
    audit = _DecisionAuditSpec("PROCUREMENT_REJECTED", {"note": decision_note})
    return _commit_procurement_decision(db, proposal, analytics, actor, audit)
