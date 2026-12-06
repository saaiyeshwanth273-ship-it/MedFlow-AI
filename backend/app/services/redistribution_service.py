"""Redistribution proposal generation (deduplicated) and human proposal creation."""

from __future__ import annotations

import math
from datetime import timedelta

import numpy as np
from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.db.models import TransferProposal, User
from app.domain.config import DEFAULT_DOMAIN_CONFIG
from app.domain.depletion import evaluate_stockout_risk
from app.domain.explainer import build_transfer_evidence
from app.domain.redistribution import compute_proposal_expiry_date, validate_transfer_constraints
from app.domain.types import BatchInput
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
    approve_transfer_proposal,
    build_live_transfer_context,
    complete_transfer_proposal,
    reject_transfer_proposal,
)
from app.services.serializers import serialize_evidence_json, serialize_transfer_proposals

__all__ = [
    "approve_transfer_proposal",
    "complete_transfer_proposal",
    "create_human_transfer_proposal",
    "generate_optimizer_proposals",
    "reject_transfer_proposal",
]


def generate_optimizer_proposals(
    db: Session,
    *,
    scenario_key: str,
    actor: User,
    analytics: AnalyticsService,
) -> GenerateProposalsResponse:
    """Run optimizer, deduplicate against active proposals, and attribute to system_optimizer."""
    inv_repo, prop_repo = InventoryRepository(db), ProposalRepository(db)
    meta = inv_repo.get_metadata(scenario_key)
    expired_swept = prop_repo.sweep_expired_transfers(scenario_key, meta.as_of_date)

    analysis = analytics.get_analysis(db, scenario_key)
    system_actor = UserRepository(db).get_system_actor()
    if system_actor is None:
        raise ConflictError(
            "System optimizer actor is missing; re-run seed.", code="SYSTEM_MISSING"
        )

    existing_keys = prop_repo.active_transfer_keys(scenario_key)
    created_rows: list[TransferProposal] = []
    skipped = 0

    for cand in analysis.snapshot.transfer_candidates:
        if actor.role == "facility_manager" and actor.facility_id not in (
            cand.from_facility_id,
            cand.to_facility_id,
        ):
            continue
        key = (cand.from_facility_id, cand.to_facility_id, cand.medicine_id, cand.batch_id)
        if key in existing_keys:
            skipped += 1
            continue
        existing_keys.add(key)
        row = TransferProposal(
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
            requested_by_user_id=system_actor.id,
            explanation_json=serialize_evidence_json(cand.evidence),
        )
        db.add(row)
        created_rows.append(row)

    db.flush()
    if created_rows or expired_swept:
        inv_repo.bump_data_version(scenario_key)
        analytics.invalidate(scenario_key)

    record_audit_event(
        db,
        actor=actor,
        action="TRANSFER_GENERATE",
        resource_type="transfer_proposal",
        resource_id=scenario_key,
        outcome="SUCCESS",
        detail={"created": len(created_rows), "skipped": skipped, "expired": expired_swept},
    )
    db.commit()
    return GenerateProposalsResponse(
        created_count=len(created_rows),
        skipped_duplicates=skipped,
        expired_swept=expired_swept,
        proposals=serialize_transfer_proposals(db, created_rows),
    )


def create_human_transfer_proposal(
    db: Session,
    *,
    req: CreateHumanTransferRequest,
    actor: User,
    analytics: AnalyticsService,
) -> TransferProposalResponse:
    """Create a HUMAN-sourced transfer proposal subject to BOLA, constraints, & no self-approval."""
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

    inv_repo = InventoryRepository(db)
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

    analytics.invalidate(req.scenario)
    analysis = analytics.get_analysis(db, req.scenario)
    ctx = build_live_transfer_context(
        analysis=analysis,
        donor_fid=req.from_facility_id,
        receiver_fid=req.to_facility_id,
        medicine_id=req.medicine_id,
        batch_orm=batch_orm,
        quantity=req.quantity,
        already_reserved_by_this_proposal=False,
    )
    violations = validate_transfer_constraints(ctx, DEFAULT_DOMAIN_CONFIG)
    if violations:
        raise ConflictError(
            f"Transfer violates hard constraints: {', '.join(violations)}",
            code="CONSTRAINT_VIOLATION",
        )

    cfg = DEFAULT_DOMAIN_CONFIG
    arrival_date = analysis.loaded.as_of_date + timedelta(
        days=max(1, int(math.ceil(ctx.transit_hours / 24.0 + cfg.dispatch_buffer_days)))
    )
    rec_lt = analysis.loaded.lead_times[(req.to_facility_id, req.medicine_id)]
    after_risk = evaluate_stockout_risk(
        forecast=ctx.receiver_forecast,
        batches=[
            *ctx.receiver_existing_batches,
            BatchInput(
                -999,
                f"INBOUND-{batch_orm.batch_code}",
                req.to_facility_id,
                req.medicine_id,
                req.quantity,
                0,
                batch_orm.expiry_date,
                arrival_date,
            ),
        ],
        lead_time=rec_lt,
        medicine=ctx.medicine,
        as_of_date=analysis.loaded.as_of_date,
        rng=np.random.default_rng(analysis.loaded.seed_value + req.to_facility_id * 1000),
        config=cfg,
    )
    exp_at_risk = {e.batch_id: e.units_at_risk for e in analysis.snapshot.expiry_results}.get(
        batch_orm.id, 0
    )
    exp_saved = min(req.quantity, exp_at_risk)
    est_cost = round(
        ctx.distance_km * cfg.transfer_cost_per_km
        + req.quantity * cfg.transfer_handling_cost_per_unit,
        2,
    )
    evidence = build_transfer_evidence(
        donor=ctx.donor,
        receiver=ctx.receiver,
        medicine=ctx.medicine,
        batch_code=batch_orm.batch_code,
        quantity=req.quantity,
        distance_km=ctx.distance_km,
        eta_hours=ctx.transit_hours,
        receiver_forecast=ctx.receiver_forecast,
        receiver_lead_time=rec_lt,
        risk_before=ctx.receiver_risk,
        risk_after=after_risk,
        expiry_units_at_risk=exp_at_risk,
        expiry_units_saved=exp_saved,
        config=cfg,
    )
    row = TransferProposal(
        scenario_key=req.scenario,
        from_facility_id=req.from_facility_id,
        to_facility_id=req.to_facility_id,
        medicine_id=req.medicine_id,
        batch_id=req.batch_id,
        quantity=req.quantity,
        distance_km=round(ctx.distance_km, 2),
        eta_hours=round(ctx.transit_hours, 2),
        remaining_shelf_life_on_arrival_days=(batch_orm.expiry_date - arrival_date).days,
        estimated_cost=est_cost,
        risk_before=ctx.receiver_risk.risk_level.value,
        risk_after=after_risk.risk_level.value,
        stockout_prob_before=ctx.receiver_risk.stockout_probability or 0.0,
        stockout_prob_after=after_risk.stockout_probability or 0.0,
        expiry_units_rescued=exp_saved,
        status="PROPOSED",
        proposal_source="HUMAN",
        expires_on_date=compute_proposal_expiry_date(
            as_of_date=analysis.loaded.as_of_date,
            receiver_risk=ctx.receiver_risk,
            transit_hours=ctx.transit_hours,
            batch_expiry_date=batch_orm.expiry_date,
            config=cfg,
        ),
        requested_by_user_id=actor.id,
        explanation_json=serialize_evidence_json(evidence),
    )
    db.add(row)
    db.flush()
    inv_repo.bump_data_version(req.scenario)
    analytics.invalidate(req.scenario)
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
