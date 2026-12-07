"""Constrained smart redistribution optimizer (urgency-ranked multi-factor greedy matcher)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import NotRequired, TypedDict, Unpack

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
    DonorBatchCandidate,
    NetworkContext,
    ReceiverTarget,
    ScoredBatch,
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
    "RedistributionRequest",
    "TransferCheckContext",
    "compute_donor_surplus",
    "compute_proposal_expiry_date",
    "optimize_redistribution",
    "optimize_redistribution_request",
    "validate_transfer_constraints",
]


@dataclass(frozen=True)
class RedistributionRequest:
    """Inputs for constrained smart redistribution optimization."""

    facilities: dict[int, FacilityInput]
    medicines: dict[int, MedicineInput]
    batches_by_pair: dict[tuple[int, int], list[BatchInput]]
    forecasts: dict[tuple[int, int], ForecastResult]
    risks: dict[tuple[int, int], StockoutRiskResult]
    expiry_by_batch: dict[int, BatchExpiryResult]
    lead_times: dict[tuple[int, int], LeadTimeInput]
    distances: dict[tuple[int, int], tuple[float, float]]
    as_of_date: date
    seed: int
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG


class RedistributionKwargs(TypedDict):
    """Keyword-argument contract for ``optimize_redistribution``."""

    facilities: dict[int, FacilityInput]
    medicines: dict[int, MedicineInput]
    batches_by_pair: dict[tuple[int, int], list[BatchInput]]
    forecasts: dict[tuple[int, int], ForecastResult]
    risks: dict[tuple[int, int], StockoutRiskResult]
    expiry_by_batch: dict[int, BatchExpiryResult]
    lead_times: dict[tuple[int, int], LeadTimeInput]
    distances: dict[tuple[int, int], tuple[float, float]]
    as_of_date: date
    seed: int
    config: NotRequired[DomainConfig]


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
    target: ReceiverTarget,
    scored: ScoredBatch,
    after_batches: list[BatchInput],
) -> None:
    donor_fid, rec_fid, med_id = scored.donor_fid, target.rec_fid, target.med_id
    state.batch_rem[scored.batch.id] -= scored.qty
    state.pair_usable_rem[(donor_fid, med_id)] -= scored.qty
    state.donor_surplus_rem[(donor_fid, med_id)] -= scored.qty
    state.vehicle_rem[donor_fid] -= scored.qty
    state.storage_used[rec_fid] += scored.qty
    state.sim_batches[(rec_fid, med_id)] = after_batches


def _try_commit_scored(
    net: NetworkContext,
    state: AllocationState,
    target: ReceiverTarget,
    scored: ScoredBatch,
    proposals: list[TransferCandidate],
) -> ReceiverTarget:
    donor_fid, rec_fid, med_id = scored.donor_fid, target.rec_fid, target.med_id
    cap_store = net.facilities[rec_fid].storage_capacity_units
    final_qty = min(
        scored.qty,
        target.deficit,
        state.batch_rem.get(scored.batch.id, 0),
        state.donor_surplus_rem.get((donor_fid, med_id), 0),
        state.vehicle_rem.get(donor_fid, 0),
        max(0, cap_store - state.storage_used[rec_fid]),
    )
    if final_qty <= 0:
        return target
    cand_info = DonorBatchCandidate(donor_fid, scored.batch, (scored.dist_km, scored.transit_h))
    ctx = make_check_context(net, state, target, cand_info, final_qty)
    if validate_transfer_constraints(ctx, net.config):
        return target
    committed = ScoredBatch(
        donor_fid, scored.batch, final_qty, scored.dist_km, scored.transit_h, scored.score
    )
    cand, after_risk, after_batches = build_transfer_candidate(
        net, state, target, committed, len(proposals)
    )
    proposals.append(cand)
    _apply_allocation(state, target, committed, after_batches)
    return ReceiverTarget(rec_fid, med_id, target.deficit - final_qty, after_risk)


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
    target = ReceiverTarget(rec_fid, med_id, deficit, rec_risk)
    scored = rank_donor_batches(net, state, target)
    for row in scored:
        if target.deficit <= 0:
            break
        target = _try_commit_scored(net, state, target, row, proposals)


def optimize_redistribution_request(req: RedistributionRequest) -> list[TransferCandidate]:
    """Urgency-ranked constrained greedy matcher with zero double-allocation."""
    net = NetworkContext(
        req.facilities,
        req.medicines,
        req.batches_by_pair,
        req.forecasts,
        req.risks,
        req.expiry_by_batch,
        req.lead_times,
        req.distances,
        req.as_of_date,
        req.seed,
        req.config,
    )
    state = init_allocation_state(net)
    proposals: list[TransferCandidate] = []
    for rec_fid, med_id in _prioritized_shortage_pairs(net):
        _allocate_receiver_deficit(net, state, rec_fid, med_id, proposals)
    return proposals


def optimize_redistribution(**kwargs: Unpack[RedistributionKwargs]) -> list[TransferCandidate]:
    """Urgency-ranked constrained greedy matcher with zero double-allocation."""
    return optimize_redistribution_request(RedistributionRequest(**kwargs))
