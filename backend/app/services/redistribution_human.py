"""Human-created transfer proposal risk simulation and ORM row builder."""

from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np

from app.db.models import StockBatch, TransferProposal, User
from app.domain.config import DEFAULT_DOMAIN_CONFIG
from app.domain.depletion import evaluate_stockout_risk
from app.domain.explainer import build_transfer_evidence
from app.domain.redistribution import TransferCheckContext, compute_proposal_expiry_date
from app.domain.types import BatchInput, EvidenceBundle, StockoutRiskResult
from app.schemas.redistribution import CreateHumanTransferRequest
from app.services.analytics_service import CachedAnalysis
from app.services.serializers import serialize_evidence_json


def _simulate_inbound_stockout(
    req: CreateHumanTransferRequest,
    analysis: CachedAnalysis,
    batch_orm: StockBatch,
    ctx: TransferCheckContext,
    arrival: date,
) -> StockoutRiskResult:
    cfg = DEFAULT_DOMAIN_CONFIG
    rec_lt = analysis.loaded.lead_times[(req.to_facility_id, req.medicine_id)]
    inbound = BatchInput(
        -999,
        f"INBOUND-{batch_orm.batch_code}",
        req.to_facility_id,
        req.medicine_id,
        req.quantity,
        0,
        batch_orm.expiry_date,
        arrival,
    )
    return evaluate_stockout_risk(
        forecast=ctx.receiver_forecast,
        batches=[*ctx.receiver_existing_batches, inbound],
        lead_time=rec_lt,
        medicine=ctx.medicine,
        as_of_date=analysis.loaded.as_of_date,
        rng=np.random.default_rng(analysis.loaded.seed_value + req.to_facility_id * 1000),
        config=cfg,
    )


def _build_human_evidence(
    req: CreateHumanTransferRequest,
    analysis: CachedAnalysis,
    batch_orm: StockBatch,
    ctx: TransferCheckContext,
    after_risk: StockoutRiskResult,
) -> tuple[int, float, EvidenceBundle]:
    cfg = DEFAULT_DOMAIN_CONFIG
    rec_lt = analysis.loaded.lead_times[(req.to_facility_id, req.medicine_id)]
    exp_risk = {e.batch_id: e.units_at_risk for e in analysis.snapshot.expiry_results}.get(
        batch_orm.id, 0
    )
    exp_saved = min(req.quantity, exp_risk)
    cost = round(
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
        expiry_units_at_risk=exp_risk,
        expiry_units_saved=exp_saved,
        config=cfg,
    )
    return exp_saved, cost, evidence


def _assemble_human_orm(
    req: CreateHumanTransferRequest,
    actor: User,
    ctx: TransferCheckContext,
    after_risk: StockoutRiskResult,
    metrics: tuple[int, int, float, date, EvidenceBundle],
) -> TransferProposal:
    shelf_days, exp_saved, cost, expires, evidence = metrics
    return TransferProposal(
        scenario_key=req.scenario,
        from_facility_id=req.from_facility_id,
        to_facility_id=req.to_facility_id,
        medicine_id=req.medicine_id,
        batch_id=req.batch_id,
        quantity=req.quantity,
        distance_km=round(ctx.distance_km, 2),
        eta_hours=round(ctx.transit_hours, 2),
        remaining_shelf_life_on_arrival_days=shelf_days,
        estimated_cost=cost,
        risk_before=ctx.receiver_risk.risk_level.value,
        risk_after=after_risk.risk_level.value,
        stockout_prob_before=ctx.receiver_risk.stockout_probability or 0.0,
        stockout_prob_after=after_risk.stockout_probability or 0.0,
        expiry_units_rescued=exp_saved,
        status="PROPOSED",
        proposal_source="HUMAN",
        expires_on_date=expires,
        requested_by_user_id=actor.id,
        explanation_json=serialize_evidence_json(evidence),
    )


def build_human_proposal_row(
    req: CreateHumanTransferRequest,
    actor: User,
    analysis: CachedAnalysis,
    batch_orm: StockBatch,
    ctx: TransferCheckContext,
) -> TransferProposal:
    """Compute post-transfer risk/evidence and construct a HUMAN TransferProposal ORM row."""
    cfg = DEFAULT_DOMAIN_CONFIG
    offset = max(1, int(math.ceil(ctx.transit_hours / 24.0 + cfg.dispatch_buffer_days)))
    arrival = analysis.loaded.as_of_date + timedelta(days=offset)
    after_risk = _simulate_inbound_stockout(req, analysis, batch_orm, ctx, arrival)
    exp_saved, cost, evidence = _build_human_evidence(req, analysis, batch_orm, ctx, after_risk)
    expires = compute_proposal_expiry_date(
        as_of_date=analysis.loaded.as_of_date,
        receiver_risk=ctx.receiver_risk,
        transit_hours=ctx.transit_hours,
        batch_expiry_date=batch_orm.expiry_date,
        config=cfg,
    )
    shelf_days = (batch_orm.expiry_date - arrival).days
    return _assemble_human_orm(
        req, actor, ctx, after_risk, (shelf_days, exp_saved, cost, expires, evidence)
    )
