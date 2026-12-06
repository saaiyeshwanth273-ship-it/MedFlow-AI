"""Candidate builder computing post-transfer risk and evidence for redistribution."""

from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np

from app.domain.depletion import evaluate_stockout_risk
from app.domain.explainer import build_transfer_evidence
from app.domain.redistribution_constraints import compute_proposal_expiry_date
from app.domain.redistribution_scoring import AllocationState, NetworkContext
from app.domain.types import BatchInput, EvidenceBundle, StockoutRiskResult, TransferCandidate


def _simulate_inbound_risk(
    net: NetworkContext,
    rec_fid: int,
    med_id: int,
    batch: BatchInput,
    qty: int,
    arrival_date: date,
    existing_batches: list[BatchInput],
    idx: int,
) -> tuple[StockoutRiskResult, list[BatchInput]]:
    inbound = BatchInput(
        -idx - 1,
        f"INBOUND-{batch.batch_code}",
        rec_fid,
        med_id,
        qty,
        0,
        batch.expiry_date,
        arrival_date,
    )
    after_batches = [*existing_batches, inbound]
    after_risk = evaluate_stockout_risk(
        forecast=net.forecasts[(rec_fid, med_id)],
        batches=after_batches,
        lead_time=net.lead_times[(rec_fid, med_id)],
        medicine=net.medicines[med_id],
        as_of_date=net.as_of_date,
        rng=np.random.default_rng(net.seed + rec_fid * 1000 + med_id),
        config=net.config,
    )
    return after_risk, after_batches


def _make_evidence(
    net: NetworkContext,
    donor_fid: int,
    rec_fid: int,
    med_id: int,
    batch: BatchInput,
    qty: int,
    dist_km: float,
    transit_h: float,
    rec_risk: StockoutRiskResult,
    after_risk: StockoutRiskResult,
) -> tuple[int, float, EvidenceBundle]:
    b_exp = net.expiry_by_batch.get(batch.id)
    exp_at_risk = b_exp.units_at_risk if b_exp else 0
    exp_saved = min(qty, exp_at_risk)
    cfg = net.config
    est_cost = round(
        dist_km * cfg.transfer_cost_per_km + qty * cfg.transfer_handling_cost_per_unit, 2
    )
    evidence = build_transfer_evidence(
        donor=net.facilities[donor_fid],
        receiver=net.facilities[rec_fid],
        medicine=net.medicines[med_id],
        batch_code=batch.batch_code,
        quantity=qty,
        distance_km=dist_km,
        eta_hours=transit_h,
        receiver_forecast=net.forecasts[(rec_fid, med_id)],
        receiver_lead_time=net.lead_times[(rec_fid, med_id)],
        risk_before=rec_risk,
        risk_after=after_risk,
        expiry_units_at_risk=exp_at_risk,
        expiry_units_saved=exp_saved,
        config=cfg,
    )
    return exp_saved, est_cost, evidence


def _pack_candidate(
    donor_fid: int,
    rec_fid: int,
    med_id: int,
    batch: BatchInput,
    qty: int,
    dist_km: float,
    transit_h: float,
    score: float,
    arrival_date: date,
    est_cost: float,
    rec_risk: StockoutRiskResult,
    after_risk: StockoutRiskResult,
    exp_saved: int,
    expires_on: date,
    evidence: EvidenceBundle,
) -> TransferCandidate:
    return TransferCandidate(
        donor_fid,
        rec_fid,
        med_id,
        batch.id,
        qty,
        round(dist_km, 2),
        round(transit_h, 2),
        (batch.expiry_date - arrival_date).days,
        est_cost,
        rec_risk.risk_level,
        after_risk.risk_level,
        rec_risk.stockout_probability or 0.0,
        after_risk.stockout_probability or 0.0,
        exp_saved,
        expires_on,
        round(score, 4),
        evidence,
    )


def build_transfer_candidate(
    net: NetworkContext,
    state: AllocationState,
    scored: tuple[int, BatchInput, int, float, float, float],
    rec_fid: int,
    med_id: int,
    rec_risk: StockoutRiskResult,
    proposal_idx: int,
) -> tuple[TransferCandidate, StockoutRiskResult, list[BatchInput]]:
    """Build a scored TransferCandidate with post-transfer risk and structured evidence."""
    donor_fid, batch, qty, dist_km, transit_h, score = scored
    offset = max(1, int(math.ceil(transit_h / 24.0 + net.config.dispatch_buffer_days)))
    arrival_date = net.as_of_date + timedelta(days=offset)
    after_risk, after_batches = _simulate_inbound_risk(
        net,
        rec_fid,
        med_id,
        batch,
        qty,
        arrival_date,
        state.sim_batches[(rec_fid, med_id)],
        proposal_idx,
    )
    exp_saved, est_cost, evidence = _make_evidence(
        net, donor_fid, rec_fid, med_id, batch, qty, dist_km, transit_h, rec_risk, after_risk
    )
    expires_on = compute_proposal_expiry_date(
        as_of_date=net.as_of_date,
        receiver_risk=rec_risk,
        transit_hours=transit_h,
        batch_expiry_date=batch.expiry_date,
        config=net.config,
    )
    args = (donor_fid, rec_fid, med_id, batch, qty, dist_km, transit_h, score)
    cand = _pack_candidate(
        *args, arrival_date, est_cost, rec_risk, after_risk, exp_saved, expires_on, evidence
    )
    return cand, after_risk, after_batches
