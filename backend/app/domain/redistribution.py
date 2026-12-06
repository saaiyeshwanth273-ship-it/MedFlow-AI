"""Constrained smart redistribution optimizer (urgency-ranked multi-factor greedy matcher)."""

from __future__ import annotations

import math
from datetime import date

from app.domain.config import DEFAULT_DOMAIN_CONFIG, DomainConfig
from app.domain.redistribution_builder import build_transfer_candidate
from app.domain.redistribution_constraints import (
    TransferCheckContext,
    compute_donor_surplus,
    compute_proposal_expiry_date,
    validate_transfer_constraints,
)
from app.domain.redistribution_scoring import (
    AllocationState,
    NetworkContext,
    init_allocation_state,
    make_check_context,
    rank_donor_batches,
)
from app.domain.types import (
    BatchExpiryResult,
    BatchInput,
    FacilityInput,
    ForecastMethod,
    ForecastResult,
    LeadTimeInput,
    MedicineInput,
    RiskLevel,
    StockoutRiskResult,
    TransferCandidate,
)

__all__ = [
    "TransferCheckContext",
    "compute_donor_surplus",
    "compute_proposal_expiry_date",
    "optimize_redistribution",
    "validate_transfer_constraints",
]

_RISK_PRIORITY: dict[RiskLevel, int] = {
    RiskLevel.CRITICAL: 4,
    RiskLevel.HIGH: 3,
    RiskLevel.MEDIUM: 2,
    RiskLevel.LOW: 1,
    RiskLevel.UNKNOWN: 0,
}


def _prioritized_shortage_pairs(net: NetworkContext) -> list[tuple[int, int]]:
    return sorted(
        [
            p
            for p, r in net.risks.items()
            if r.risk_level in (RiskLevel.CRITICAL, RiskLevel.HIGH)
            and net.forecasts[p].method != ForecastMethod.INSUFFICIENT_HISTORY
        ],
        key=lambda p: (
            -_RISK_PRIORITY[net.risks[p].risk_level],
            net.risks[p].days_to_stockout_p50
            if net.risks[p].days_to_stockout_p50 is not None
            else 9999.0,
            -(net.risks[p].stockout_probability or 0.0),
            p[0],
            p[1],
        ),
    )


def _apply_allocation(
    state: AllocationState,
    donor_fid: int,
    rec_fid: int,
    med_id: int,
    batch_id: int,
    qty: int,
    after_batches: list[BatchInput],
) -> None:
    state.batch_rem[batch_id] -= qty
    state.pair_usable_rem[(donor_fid, med_id)] -= qty
    state.donor_surplus_rem[(donor_fid, med_id)] -= qty
    state.vehicle_rem[donor_fid] -= qty
    state.storage_used[rec_fid] += qty
    state.sim_batches[(rec_fid, med_id)] = after_batches


def _try_commit_scored(
    net: NetworkContext,
    state: AllocationState,
    scored_row: tuple[int, BatchInput, int, float, float, float],
    rec_fid: int,
    med_id: int,
    deficit: int,
    rec_risk: StockoutRiskResult,
    proposals: list[TransferCandidate],
) -> tuple[int, StockoutRiskResult]:
    donor_fid, batch, qty, dist_km, transit_h, score = scored_row
    cap_store = net.facilities[rec_fid].storage_capacity_units
    final_qty = min(
        qty,
        deficit,
        state.batch_rem.get(batch.id, 0),
        state.donor_surplus_rem.get((donor_fid, med_id), 0),
        state.vehicle_rem.get(donor_fid, 0),
        max(0, cap_store - state.storage_used[rec_fid]),
    )
    if final_qty <= 0:
        return deficit, rec_risk
    ctx = make_check_context(
        net, state, donor_fid, rec_fid, med_id, batch, rec_risk, (dist_km, transit_h), final_qty
    )
    if validate_transfer_constraints(ctx, net.config):
        return deficit, rec_risk
    row = (donor_fid, batch, final_qty, dist_km, transit_h, score)
    cand, after_risk, after_batches = build_transfer_candidate(
        net, state, row, rec_fid, med_id, rec_risk, len(proposals)
    )
    proposals.append(cand)
    _apply_allocation(state, donor_fid, rec_fid, med_id, batch.id, final_qty, after_batches)
    return deficit - final_qty, after_risk


def _allocate_receiver_deficit(
    net: NetworkContext,
    state: AllocationState,
    rec_fid: int,
    med_id: int,
    proposals: list[TransferCandidate],
) -> None:
    rec_fc = net.forecasts[(rec_fid, med_id)]
    rec_risk = net.risks[(rec_fid, med_id)]
    cover = sum(rec_fc.daily_p50[: net.config.redistribution_horizon_days]) + rec_risk.safety_stock
    deficit = max(0, int(math.ceil(cover)) - state.pair_usable_rem.get((rec_fid, med_id), 0))
    if deficit <= 0:
        return
    scored = rank_donor_batches(net, state, rec_fid, med_id, deficit, rec_risk)
    for row in scored:
        if deficit <= 0:
            break
        deficit, rec_risk = _try_commit_scored(
            net, state, row, rec_fid, med_id, deficit, rec_risk, proposals
        )


def optimize_redistribution(
    *,
    facilities: dict[int, FacilityInput],
    medicines: dict[int, MedicineInput],
    batches_by_pair: dict[tuple[int, int], list[BatchInput]],
    forecasts: dict[tuple[int, int], ForecastResult],
    risks: dict[tuple[int, int], StockoutRiskResult],
    expiry_by_batch: dict[int, BatchExpiryResult],
    lead_times: dict[tuple[int, int], LeadTimeInput],
    distances: dict[tuple[int, int], tuple[float, float]],
    as_of_date: date,
    seed: int,
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG,
) -> list[TransferCandidate]:
    """Urgency-ranked constrained greedy matcher with zero double-allocation."""
    net = NetworkContext(
        facilities,
        medicines,
        batches_by_pair,
        forecasts,
        risks,
        expiry_by_batch,
        lead_times,
        distances,
        as_of_date,
        seed,
        config,
    )
    state = init_allocation_state(net)
    proposals: list[TransferCandidate] = []
    for rec_fid, med_id in _prioritized_shortage_pairs(net):
        _allocate_receiver_deficit(net, state, rec_fid, med_id, proposals)
    return proposals
