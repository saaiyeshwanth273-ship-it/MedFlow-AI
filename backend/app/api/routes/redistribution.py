"""Smart redistribution proposal queue and human approval lifecycle routes."""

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
from app.schemas.redistribution import (
    CreateHumanTransferRequest,
    GenerateProposalsRequest,
    GenerateProposalsResponse,
    ProposalDecisionRequest,
    RejectDecisionRequest,
    TransferProposalResponse,
)
from app.services.redistribution_service import (
    approve_transfer_proposal,
    complete_transfer_proposal,
    create_human_transfer_proposal,
    generate_optimizer_proposals,
    reject_transfer_proposal,
)
from app.services.serializers import serialize_transfer_proposals

router = APIRouter(prefix="/redistribution", tags=["redistribution"])


@router.get("/proposals", response_model=PaginatedResponse[TransferProposalResponse])
def list_proposals(
    request: Request,
    scenario: ScenarioKey = Query(default="main"),
    status: Literal["PROPOSED", "APPROVED", "REJECTED", "COMPLETED", "EXPIRED"] | None = Query(
        default=None
    ),
    facility_id: int | None = Query(default=None, ge=1),
    medicine_id: int | None = Query(default=None, ge=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[TransferProposalResponse]:
    """Return paginated transfer proposals after sweeping expired proposals against as_of_date."""
    meta = InventoryRepository(db).get_metadata(scenario)
    prop_repo = ProposalRepository(db)
    swept = prop_repo.sweep_expired_transfers(scenario, meta.as_of_date)
    if swept:
        db.commit()
        get_container(request).analytics.invalidate(scenario)

    rows, total = prop_repo.list_transfers(
        scenario_key=scenario,
        page=page,
        page_size=page_size,
        status=status,
        facility_id=facility_id,
        medicine_id=medicine_id,
    )
    return PaginatedResponse(
        items=serialize_transfer_proposals(db, rows), total=total, page=page, page_size=page_size
    )


@router.post("/generate", response_model=GenerateProposalsResponse)
def generate_proposals(
    payload: GenerateProposalsRequest,
    request: Request,
    actor: User = Depends(require_planner_or_officer),
    _csrf: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> GenerateProposalsResponse:
    """Run deterministic optimizer (deduplicated) attributing proposals to system_optimizer."""
    return generate_optimizer_proposals(
        db,
        scenario_key=payload.scenario,
        actor=actor,
        analytics=get_container(request).analytics,
    )


@router.post("/proposals", response_model=TransferProposalResponse, status_code=201)
def create_human_proposal(
    payload: CreateHumanTransferRequest,
    request: Request,
    actor: User = Depends(require_planner_or_officer),
    _csrf: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> TransferProposalResponse:
    """Create a human transfer proposal subject to BOLA, constraints, and no self-approval."""
    return create_human_transfer_proposal(
        db, req=payload, actor=actor, analytics=get_container(request).analytics
    )


@router.post("/proposals/{proposal_id}/approve", response_model=TransferProposalResponse)
def approve_proposal(
    proposal_id: int,
    payload: ProposalDecisionRequest,
    request: Request,
    actor: User = Depends(require_supply_officer),
    _csrf: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> TransferProposalResponse:
    """Approve a proposal (supply_officer only, live constraint re-validation & optimistic lock)."""
    return approve_transfer_proposal(
        db,
        proposal_id=proposal_id,
        decision_note=payload.decision_note,
        actor=actor,
        analytics=get_container(request).analytics,
    )


@router.post("/proposals/{proposal_id}/reject", response_model=TransferProposalResponse)
def reject_proposal(
    proposal_id: int,
    payload: RejectDecisionRequest,
    request: Request,
    actor: User = Depends(require_supply_officer),
    _csrf: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> TransferProposalResponse:
    """Reject a proposal with mandatory audit reason (supply_officer only)."""
    return reject_transfer_proposal(
        db,
        proposal_id=proposal_id,
        decision_note=payload.decision_note,
        actor=actor,
        analytics=get_container(request).analytics,
    )


@router.post("/proposals/{proposal_id}/complete", response_model=TransferProposalResponse)
def complete_proposal(
    proposal_id: int,
    payload: ProposalDecisionRequest,
    request: Request,
    actor: User = Depends(require_supply_officer),
    _csrf: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> TransferProposalResponse:
    """Execute simulated completion after live constraint re-validation (supply_officer only)."""
    return complete_transfer_proposal(
        db,
        proposal_id=proposal_id,
        decision_note=payload.decision_note,
        actor=actor,
        analytics=get_container(request).analytics,
    )
