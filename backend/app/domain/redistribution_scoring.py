"""Scoring and state tracking helpers for constrained smart redistribution."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

from app.domain.config import DomainConfig
from app.domain.depletion import (
    ReceiverConsumabilityInput,
    simulate_receiver_consumable_for_input,
)
from app.domain.redistribution_constraints import (
    TransferCheckContext,
    compute_donor_surplus,
    validate_transfer_constraints,
)
from app.domain.types import (
    BatchExpiryResult,
    BatchInput,
    FacilityInput,
    ForecastResult,
    LeadTimeInput,
    MedicineInput,
    StockoutRiskResult,
)


@dataclass
class AllocationState:
    """Monotonic residual capacity trackers preventing any double allocation."""

    batch_rem: dict[int, int]
    pair_usable_rem: dict[tuple[int, int], int]
    donor_surplus_rem: dict[tuple[int, int], int]
    vehicle_rem: dict[int, int]
    storage_used: dict[int, int]
    sim_batches: dict[tuple[int, int], list[BatchInput]]


@dataclass(frozen=True)
class NetworkContext:
    """Read-only shared lookup maps passed across redistribution scoring helpers."""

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
    config: DomainConfig


@dataclass(frozen=True)
class ReceiverTarget:
    """Receiver facility-medicine deficit target being matched."""

    rec_fid: int
    med_id: int
    deficit: int
    rec_risk: StockoutRiskResult


@dataclass(frozen=True)
class DonorBatchCandidate:
    """Candidate donor batch paired with precomputed road distance and transit time."""

    donor_fid: int
    batch: BatchInput
    dist_info: tuple[float, float]


@dataclass(frozen=True)
class ScoredBatch:
    """Feasible donor batch transfer candidate ranked by multi-factor score."""

    donor_fid: int
    batch: BatchInput
    qty: int
    dist_km: float
    transit_h: float
    score: float


def init_allocation_state(net: NetworkContext) -> AllocationState:
    """Initialize residual batch, surplus, vehicle, and storage capacities."""
    batch_rem = {
        b.id: b.available_quantity
        for blist in net.batches_by_pair.values()
        for b in blist
        if b.expiry_date > net.as_of_date and b.available_quantity > 0
    }
    pair_usable = {
        p: sum(batch_rem.get(b.id, 0) for b in net.batches_by_pair.get(p, [])) for p in net.risks
    }
    surplus = {
        p: compute_donor_surplus(
            usable_stock=pair_usable.get(p, 0),
            forecast=net.forecasts[p],
            safety_stock=net.risks[p].safety_stock,
            config=net.config,
        )
        for p in net.risks
    }
    veh = {fid: fac.vehicle_capacity_units for fid, fac in net.facilities.items()}
    store = {
        fid: sum(pair_usable.get((fid, mid), 0) for mid in net.medicines) for fid in net.facilities
    }
    sim = {p: list(net.batches_by_pair.get(p, [])) for p in net.risks}
    return AllocationState(batch_rem, pair_usable, surplus, veh, store, sim)


def make_check_context(
    net: NetworkContext,
    state: AllocationState,
    target: ReceiverTarget,
    cand: DonorBatchCandidate,
    qty: int,
) -> TransferCheckContext:
    """Construct a TransferCheckContext from current mutable allocation state."""
    donor_fid, rec_fid, med_id = cand.donor_fid, target.rec_fid, target.med_id
    return TransferCheckContext(
        donor=net.facilities[donor_fid],
        receiver=net.facilities[rec_fid],
        medicine=net.medicines[med_id],
        donor_batch=cand.batch,
        donor_batch_available_qty=state.batch_rem[cand.batch.id],
        donor_usable_stock=state.pair_usable_rem[(donor_fid, med_id)],
        donor_safety_stock=net.risks[(donor_fid, med_id)].safety_stock,
        donor_remaining_vehicle_capacity=state.vehicle_rem[donor_fid],
        receiver_existing_batches=state.sim_batches[(rec_fid, med_id)],
        receiver_total_storage_used=state.storage_used[rec_fid],
        receiver_forecast=net.forecasts[(rec_fid, med_id)],
        receiver_risk=target.rec_risk,
        distance_km=cand.dist_info[0],
        transit_hours=cand.dist_info[1],
        quantity=qty,
        as_of_date=net.as_of_date,
    )


def _max_feasible_qty(
    net: NetworkContext,
    state: AllocationState,
    target: ReceiverTarget,
    cand: DonorBatchCandidate,
) -> int:
    donor_fid, rec_fid, med_id, batch = cand.donor_fid, target.rec_fid, target.med_id, cand.batch
    b_avail = state.batch_rem.get(batch.id, 0)
    if b_avail <= 0 or batch.expiry_date <= net.as_of_date:
        return 0
    surplus = state.donor_surplus_rem.get((donor_fid, med_id), 0)
    max_safety = int(
        math.floor(
            state.pair_usable_rem[(donor_fid, med_id)] - net.risks[(donor_fid, med_id)].safety_stock
        )
    )
    max_store = max(0, net.facilities[rec_fid].storage_capacity_units - state.storage_used[rec_fid])
    upper = min(
        target.deficit, b_avail, surplus, state.vehicle_rem[donor_fid], max_safety, max_store
    )
    if upper <= 0:
        return 0
    offset = max(1, int(math.ceil(cand.dist_info[1] / 24.0 + net.config.dispatch_buffer_days)))
    consumable = simulate_receiver_consumable_for_input(
        ReceiverConsumabilityInput(
            existing_batches=state.sim_batches[(rec_fid, med_id)],
            incoming_expiry_date=batch.expiry_date,
            incoming_qty=upper,
            arrival_date=net.as_of_date + timedelta(days=offset),
            daily_p50=net.forecasts[(rec_fid, med_id)].daily_p50,
            as_of_date=net.as_of_date,
        )
    )
    return min(upper, consumable)


def _evaluate_batch_score(
    net: NetworkContext,
    state: AllocationState,
    target: ReceiverTarget,
    cand: DonorBatchCandidate,
) -> ScoredBatch | None:
    qty = _max_feasible_qty(net, state, target, cand)
    if qty <= 0:
        return None
    ctx = make_check_context(net, state, target, cand, qty)
    if validate_transfer_constraints(ctx, net.config):
        return None
    b_exp = net.expiry_by_batch.get(cand.batch.id)
    exp_ratio = min(1.0, (b_exp.units_at_risk / qty) if b_exp else 0.0)
    cov_ratio = min(1.0, qty / max(1, target.deficit))
    cfg = net.config
    score = (
        cfg.score_weight_expiry * exp_ratio
        + cfg.score_weight_risk * cov_ratio
        - cfg.score_weight_distance * (cand.dist_info[0] / max(1.0, cfg.max_transfer_distance_km))
    )
    return ScoredBatch(
        cand.donor_fid, cand.batch, qty, cand.dist_info[0], cand.dist_info[1], score
    )


def rank_donor_batches(
    net: NetworkContext,
    state: AllocationState,
    target: ReceiverTarget,
) -> list[ScoredBatch]:
    """Score and rank all feasible FEFO donor batches for a deficit receiver."""
    cands: list[ScoredBatch] = []
    for donor_fid in net.facilities:
        dist_info = net.distances.get((donor_fid, target.rec_fid))
        if (
            donor_fid == target.rec_fid
            or dist_info is None
            or state.donor_surplus_rem.get((donor_fid, target.med_id), 0) <= 0
            or state.vehicle_rem.get(donor_fid, 0) <= 0
        ):
            continue
        batches = sorted(
            net.batches_by_pair.get((donor_fid, target.med_id), []),
            key=lambda b: (b.expiry_date, b.id),
        )
        for batch in batches:
            cand = DonorBatchCandidate(donor_fid, batch, dist_info)
            res = _evaluate_batch_score(net, state, target, cand)
            if res is not None:
                cands.append(res)
    cands.sort(key=lambda item: (-item.score, item.dist_km, item.donor_fid, item.batch.id))
    return cands
