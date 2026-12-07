"""Smart redistribution proposal queue and human approval lifecycle routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import (
    get_container,
    get_db,
    require_csrf,
    require_planner_or_officer,
)
from app.api.query_params import (
    AuthedRequestDeps,
    OfficerActionDeps,
    TransferProposalsQueryParams,
)
from app.db.models import User
from app.repositories.inventory_repo import InventoryRepository
from app.repositories.proposal_repo import ProposalRepository, TransferListQuery
from app.schemas.common import PaginatedResponse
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
    params: Annotated[TransferProposalsQueryParams, Depends()],
    ctx: Annotated[AuthedRequestDeps, Depends()],
) -> PaginatedResponse[TransferProposalResponse]:
    """Return paginated transfer proposals after sweeping expired proposals against as_of_date."""
    meta = InventoryRepository(ctx.db).get_metadata(params.scenario)
    prop_repo = ProposalRepository(ctx.db)
    swept = prop_repo.sweep_expired_transfers(params.scenario, meta.as_of_date)
    if swept:
        ctx.db.commit()
        ctx.container.analytics.invalidate(params.scenario)

    query = TransferListQuery(
        scenario_key=params.scenario,
        page=params.page,
        page_size=params.page_size,
        status=params.status,
        facility_id=params.facility_id,
        medicine_id=params.medicine_id,
    )
    rows, total = prop_repo.list_transfers(query)
    return PaginatedResponse(
        items=serialize_transfer_proposals(ctx.db, rows),
        total=total,
        page=params.page,
        page_size=params.page_size,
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
    ctx: Annotated[OfficerActionDeps, Depends()],
) -> TransferProposalResponse:
    """Approve a proposal (supply_officer only, live constraint re-validation & optimistic lock)."""
    return approve_transfer_proposal(
        ctx.db,
        proposal_id=proposal_id,
        decision_note=payload.decision_note,
        actor=ctx.actor,
        analytics=ctx.container.analytics,
    )


@router.post("/proposals/{proposal_id}/reject", response_model=TransferProposalResponse)
def reject_proposal(
    proposal_id: int,
    payload: RejectDecisionRequest,
    ctx: Annotated[OfficerActionDeps, Depends()],
) -> TransferProposalResponse:
    """Reject a proposal with mandatory audit reason (supply_officer only)."""
    return reject_transfer_proposal(
        ctx.db,
        proposal_id=proposal_id,
        decision_note=payload.decision_note,
        actor=ctx.actor,
        analytics=ctx.container.analytics,
    )


@router.post("/proposals/{proposal_id}/complete", response_model=TransferProposalResponse)
def complete_proposal(
    proposal_id: int,
    payload: ProposalDecisionRequest,
    ctx: Annotated[OfficerActionDeps, Depends()],
) -> TransferProposalResponse:
    """Execute simulated completion after live constraint re-validation (supply_officer only)."""
    return complete_transfer_proposal(
        ctx.db,
        proposal_id=proposal_id,
        decision_note=payload.decision_note,
        actor=ctx.actor,
        analytics=ctx.container.analytics,
    )
