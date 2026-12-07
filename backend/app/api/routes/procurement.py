"""Post-redistribution procurement recommendations and approval routes."""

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
    ProcurementProposalsQueryParams,
    ProcurementRecsQueryParams,
)
from app.db.models import User
from app.repositories.inventory_repo import InventoryRepository
from app.repositories.proposal_repo import ProcurementListQuery, ProposalRepository
from app.schemas.common import PaginatedResponse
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
    params: Annotated[ProcurementRecsQueryParams, Depends()],
    ctx: Annotated[AuthedRequestDeps, Depends()],
) -> PaginatedResponse[ProcurementRecommendationResponse]:
    """Return paginated procurement recommendations computed AFTER redistribution."""
    analysis = ctx.container.analytics.get_analysis(ctx.db, params.scenario)
    loaded, snap = analysis.loaded, analysis.snapshot
    fac_map = {f.id: f for f in loaded.facilities}
    med_map = {m.id: m for m in loaded.medicines}

    recs = [
        procurement_rec_to_schema(r, fac_map[r.facility_id], med_map[r.medicine_id])
        for r in snap.procurement_recommendations
        if params.facility_id is None or r.facility_id == params.facility_id
    ]
    start = (params.page - 1) * params.page_size
    return PaginatedResponse(
        items=recs[start : start + params.page_size],
        total=len(recs),
        page=params.page,
        page_size=params.page_size,
    )


@router.get("/proposals", response_model=PaginatedResponse[ProcurementProposalResponse])
def list_procurement_proposals(
    params: Annotated[ProcurementProposalsQueryParams, Depends()],
    ctx: Annotated[AuthedRequestDeps, Depends()],
) -> PaginatedResponse[ProcurementProposalResponse]:
    """Return paginated persisted procurement proposals."""
    meta = InventoryRepository(ctx.db).get_metadata(params.scenario)
    prop_repo = ProposalRepository(ctx.db)
    if prop_repo.sweep_expired_procurements(params.scenario, meta.as_of_date):
        ctx.db.commit()
        ctx.container.analytics.invalidate(params.scenario)

    query = ProcurementListQuery(
        scenario_key=params.scenario,
        page=params.page,
        page_size=params.page_size,
        status=params.status,
        facility_id=params.facility_id,
    )
    rows, total = prop_repo.list_procurements(query)
    return PaginatedResponse(
        items=serialize_procurement_proposals(ctx.db, rows),
        total=total,
        page=params.page,
        page_size=params.page_size,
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
    ctx: Annotated[OfficerActionDeps, Depends()],
) -> ProcurementProposalResponse:
    """Approve a procurement proposal (supply_officer only, non-self-approval, optimistic lock)."""
    return approve_procurement_proposal(
        ctx.db,
        proposal_id=proposal_id,
        decision_note=payload.decision_note,
        actor=ctx.actor,
        analytics=ctx.container.analytics,
    )


@router.post("/proposals/{proposal_id}/reject", response_model=ProcurementProposalResponse)
def reject_proposal(
    proposal_id: int,
    payload: RejectDecisionRequest,
    ctx: Annotated[OfficerActionDeps, Depends()],
) -> ProcurementProposalResponse:
    """Reject a procurement proposal with mandatory audit reason (supply_officer only)."""
    return reject_procurement_proposal(
        ctx.db,
        proposal_id=proposal_id,
        decision_note=payload.decision_note,
        actor=ctx.actor,
        analytics=ctx.container.analytics,
    )
