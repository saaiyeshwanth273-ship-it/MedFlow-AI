"""Candidate builder computing post-transfer risk and evidence for redistribution."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

from app.domain.depletion import StockoutRiskRequest, evaluate_stockout_risk_request
from app.domain.explainer import TransferEvidenceInput, build_transfer_evidence_from_input
from app.domain.redistribution_constraints import compute_proposal_expiry_date
from app.domain.redistribution_scoring import (
    AllocationState,
    NetworkContext,
    ReceiverTarget,
    ScoredBatch,
)
from app.domain.types import BatchInput, EvidenceBundle, StockoutRiskResult, TransferCandidate


@dataclass(frozen=True)
class _InboundSimRequest:
    target: ReceiverTarget
    scored: ScoredBatch
    arrival_date: date
    existing_batches: list[BatchInput]
    idx: int


@dataclass(frozen=True)
class _CandidateOutcome:
    arrival_date: date
    est_cost: float
    after_risk: StockoutRiskResult
    exp_saved: int
    expires_on: date
    evidence: EvidenceBundle


def _simulate_inbound_risk(
    net: NetworkContext,
    req: _InboundSimRequest,
) -> tuple[StockoutRiskResult, list[BatchInput]]:
    rec_fid, med_id = req.target.rec_fid, req.target.med_id
    inbound = BatchInput(
        -req.idx - 1,
        f"INBOUND-{req.scored.batch.batch_code}",
        rec_fid,
        med_id,
        req.scored.qty,
        0,
        req.scored.batch.expiry_date,
        req.arrival_date,
    )
    after_batches = [*req.existing_batches, inbound]
    after_risk = evaluate_stockout_risk_request(
        StockoutRiskRequest(
            forecast=net.forecasts[(rec_fid, med_id)],
            batches=after_batches,
            lead_time=net.lead_times[(rec_fid, med_id)],
            medicine=net.medicines[med_id],
            as_of_date=net.as_of_date,
            rng=np.random.default_rng(net.seed + rec_fid * 1000 + med_id),
            config=net.config,
        )
    )
    return after_risk, after_batches


def _make_evidence(
    net: NetworkContext,
    target: ReceiverTarget,
    scored: ScoredBatch,
    after_risk: StockoutRiskResult,
) -> tuple[int, float, EvidenceBundle]:
    b_exp = net.expiry_by_batch.get(scored.batch.id)
    exp_at_risk = b_exp.units_at_risk if b_exp else 0
    exp_saved = min(scored.qty, exp_at_risk)
    cfg = net.config
    est_cost = round(
        scored.dist_km * cfg.transfer_cost_per_km
        + scored.qty * cfg.transfer_handling_cost_per_unit,
        2,
    )
    evidence = build_transfer_evidence_from_input(
        TransferEvidenceInput(
            donor=net.facilities[scored.donor_fid],
            receiver=net.facilities[target.rec_fid],
            medicine=net.medicines[target.med_id],
            batch_code=scored.batch.batch_code,
            quantity=scored.qty,
            distance_km=scored.dist_km,
            eta_hours=scored.transit_h,
            receiver_forecast=net.forecasts[(target.rec_fid, target.med_id)],
            receiver_lead_time=net.lead_times[(target.rec_fid, target.med_id)],
            risk_before=target.rec_risk,
            risk_after=after_risk,
            expiry_units_at_risk=exp_at_risk,
            expiry_units_saved=exp_saved,
            config=cfg,
        )
    )
    return exp_saved, est_cost, evidence


def _pack_candidate(
    target: ReceiverTarget,
    scored: ScoredBatch,
    outcome: _CandidateOutcome,
) -> TransferCandidate:
    return TransferCandidate(
        scored.donor_fid,
        target.rec_fid,
        target.med_id,
        scored.batch.id,
        scored.qty,
        round(scored.dist_km, 2),
        round(scored.transit_h, 2),
        (scored.batch.expiry_date - outcome.arrival_date).days,
        outcome.est_cost,
        target.rec_risk.risk_level,
        outcome.after_risk.risk_level,
        target.rec_risk.stockout_probability or 0.0,
        outcome.after_risk.stockout_probability or 0.0,
        outcome.exp_saved,
        outcome.expires_on,
        round(scored.score, 4),
        outcome.evidence,
    )


def build_transfer_candidate(
    net: NetworkContext,
    state: AllocationState,
    target: ReceiverTarget,
    scored: ScoredBatch,
    proposal_idx: int,
) -> tuple[TransferCandidate, StockoutRiskResult, list[BatchInput]]:
    """Build a scored TransferCandidate with post-transfer risk and structured evidence."""
    offset = max(1, int(math.ceil(scored.transit_h / 24.0 + net.config.dispatch_buffer_days)))
    arrival_date = net.as_of_date + timedelta(days=offset)
    sim_req = _InboundSimRequest(
        target=target,
        scored=scored,
        arrival_date=arrival_date,
        existing_batches=state.sim_batches[(target.rec_fid, target.med_id)],
        idx=proposal_idx,
    )
    after_risk, after_batches = _simulate_inbound_risk(net, sim_req)
    exp_saved, est_cost, evidence = _make_evidence(net, target, scored, after_risk)
    expires_on = compute_proposal_expiry_date(
        as_of_date=net.as_of_date,
        receiver_risk=target.rec_risk,
        transit_hours=scored.transit_h,
        batch_expiry_date=scored.batch.expiry_date,
        config=net.config,
    )
    outcome = _CandidateOutcome(arrival_date, est_cost, after_risk, exp_saved, expires_on, evidence)
    return _pack_candidate(target, scored, outcome), after_risk, after_batches
