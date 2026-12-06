"""Post-redistribution procurement recommendations and approval routes."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import (
    get_container,
    get_current_user,
    get_db,
    require_csrf,
    require_planner_or_officer,
    require_supply_officer,
)
from app.db.models import User
from app.repositories.inventory_repo import InventoryRepository
from app.repositories.proposal_repo import ProposalRepository
from app.schemas.common import PaginatedResponse, ScenarioKey
from app.schemas.procurement import (
    CreateProcurementProposalRequest,
    ProcurementProposalResponse,
    ProcurementRecommendationResponse,
)
from app.schemas.redistribution import ProposalDecisionRequest, RejectDecisionRequest
from app.services.procurement_service import (
    approve_procurement_proposal,
    create_procurement_proposal,
    reject_procurement_proposal,
)
from app.services.serializers import procurement_rec_to_schema, serialize_procurement_proposals

router = APIRouter(prefix="/procurement", tags=["procurement"])


@router.get("/recommendations", response_model=PaginatedResponse[ProcurementRecommendationResponse])
def list_procurement_recommendations(
    request: Request,
    scenario: ScenarioKey = Query(default="main"),
    facility_id: int | None = Query(default=None, ge=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ProcurementRecommendationResponse]:
    """Return paginated procurement recommendations computed AFTER redistribution."""
    analysis = get_container(request).analytics.get_analysis(db, scenario)
    loaded, snap = analysis.loaded, analysis.snapshot
    fac_map = {f.id: f for f in loaded.facilities}
    med_map = {m.id: m for m in loaded.medicines}

    recs = [
        procurement_rec_to_schema(r, fac_map[r.facility_id], med_map[r.medicine_id])
        for r in snap.procurement_recommendations
        if facility_id is None or r.facility_id == facility_id
    ]
    start = (page - 1) * page_size
    return PaginatedResponse(
        items=recs[start : start + page_size], total=len(recs), page=page, page_size=page_size
    )


@router.get("/proposals", response_model=PaginatedResponse[ProcurementProposalResponse])
def list_procurement_proposals(
    request: Request,
    scenario: ScenarioKey = Query(default="main"),
    status: Literal["PROPOSED", "APPROVED", "REJECTED", "EXPIRED"] | None = Query(default=None),
    facility_id: int | None = Query(default=None, ge=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ProcurementProposalResponse]:
    """Return paginated persisted procurement proposals."""
    meta = InventoryRepository(db).get_metadata(scenario)
    prop_repo = ProposalRepository(db)
    if prop_repo.sweep_expired_procurements(scenario, meta.as_of_date):
        db.commit()
        get_container(request).analytics.invalidate(scenario)

    rows, total = prop_repo.list_procurements(
        scenario_key=scenario,
        page=page,
        page_size=page_size,
        status=status,
        facility_id=facility_id,
    )
    return PaginatedResponse(
        items=serialize_procurement_proposals(db, rows), total=total, page=page, page_size=page_size
    )


@router.post("/proposals", response_model=ProcurementProposalResponse, status_code=201)
def create_proposal(
    payload: CreateProcurementProposalRequest,
    request: Request,
    actor: User = Depends(require_planner_or_officer),
    _csrf: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ProcurementProposalResponse:
    """Create a human-authored procurement proposal (BOLA enforced for facility managers)."""
    return create_procurement_proposal(
        db, req=payload, actor=actor, analytics=get_container(request).analytics
    )


@router.post("/proposals/{proposal_id}/approve", response_model=ProcurementProposalResponse)
def approve_proposal(
    proposal_id: int,
    payload: ProposalDecisionRequest,
    request: Request,
    actor: User = Depends(require_supply_officer),
    _csrf: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ProcurementProposalResponse:
    """Approve a procurement proposal (supply_officer only, non-self-approval, optimistic lock)."""
    return approve_procurement_proposal(
        db,
        proposal_id=proposal_id,
        decision_note=payload.decision_note,
        actor=actor,
        analytics=get_container(request).analytics,
    )


@router.post("/proposals/{proposal_id}/reject", response_model=ProcurementProposalResponse)
def reject_proposal(
    proposal_id: int,
    payload: RejectDecisionRequest,
    request: Request,
    actor: User = Depends(require_supply_officer),
    _csrf: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ProcurementProposalResponse:
    """Reject a procurement proposal with mandatory audit reason (supply_officer only)."""
    return reject_procurement_proposal(
        db,
        proposal_id=proposal_id,
        decision_note=payload.decision_note,
        actor=actor,
        analytics=get_container(request).analytics,
    )
