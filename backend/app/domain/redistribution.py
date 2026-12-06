"""Constrained smart redistribution optimizer (urgency-ranked multi-factor greedy matcher)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

from app.domain.config import DEFAULT_DOMAIN_CONFIG, DomainConfig
from app.domain.depletion import (
    evaluate_stockout_risk,
    simulate_receiver_consumable_before_expiry,
)
from app.domain.explainer import build_transfer_evidence
from app.domain.redistribution_constraints import (
    TransferCheckContext,
    compute_donor_surplus,
    compute_proposal_expiry_date,
    validate_transfer_constraints,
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


@dataclass
class _AllocationState:
    """Monotonic residual capacity trackers preventing any double allocation."""

    batch_rem: dict[int, int]
    pair_usable_rem: dict[tuple[int, int], int]
    donor_surplus_rem: dict[tuple[int, int], int]
    vehicle_rem: dict[int, int]
    storage_used: dict[int, int]
    sim_batches: dict[tuple[int, int], list[BatchInput]]


def _init_state(
    facilities: dict[int, FacilityInput],
    medicines: dict[int, MedicineInput],
    batches_by_pair: dict[tuple[int, int], list[BatchInput]],
    forecasts: dict[tuple[int, int], ForecastResult],
    risks: dict[tuple[int, int], StockoutRiskResult],
    as_of_date: date,
    config: DomainConfig,
) -> _AllocationState:
    batch_rem = {
        b.id: b.available_quantity
        for blist in batches_by_pair.values()
        for b in blist
        if b.expiry_date > as_of_date and b.available_quantity > 0
    }
    pair_usable_rem = {
        pair: sum(batch_rem.get(b.id, 0) for b in batches_by_pair.get(pair, [])) for pair in risks
    }
    donor_surplus_rem = {
        pair: compute_donor_surplus(
            usable_stock=pair_usable_rem.get(pair, 0),
            forecast=forecasts[pair],
            safety_stock=risks[pair].safety_stock,
            config=config,
        )
        for pair in risks
    }
    vehicle_rem = {fid: fac.vehicle_capacity_units for fid, fac in facilities.items()}
    storage_used = {
        fid: sum(pair_usable_rem.get((fid, mid), 0) for mid in medicines) for fid in facilities
    }
    sim_batches = {pair: list(batches_by_pair.get(pair, [])) for pair in risks}
    return _AllocationState(
        batch_rem, pair_usable_rem, donor_surplus_rem, vehicle_rem, storage_used, sim_batches
    )


def _rank_donor_batches(
    *,
    rec_fac: FacilityInput,
    med: MedicineInput,
    deficit: int,
    facilities: dict[int, FacilityInput],
    batches_by_pair: dict[tuple[int, int], list[BatchInput]],
    state: _AllocationState,
    risks: dict[tuple[int, int], StockoutRiskResult],
    expiry_by_batch: dict[int, BatchExpiryResult],
    distances: dict[tuple[int, int], tuple[float, float]],
    rec_fc: ForecastResult,
    rec_risk: StockoutRiskResult,
    as_of_date: date,
    config: DomainConfig,
) -> list[tuple[int, BatchInput, int, float, float, float]]:
    candidates: list[tuple[int, BatchInput, int, float, float, float]] = []
    for donor_fid, donor_fac in facilities.items():
        if donor_fid == rec_fac.id:
            continue
        surplus = state.donor_surplus_rem.get((donor_fid, med.id), 0)
        dist_info = distances.get((donor_fid, rec_fac.id))
        if surplus <= 0 or state.vehicle_rem.get(donor_fid, 0) <= 0 or dist_info is None:
            continue
        dist_km, transit_h = dist_info
        arrival_offset = max(1, int(math.ceil(transit_h / 24.0 + config.dispatch_buffer_days)))
        arrival_date = as_of_date + timedelta(days=arrival_offset)

        for batch in sorted(
            batches_by_pair.get((donor_fid, med.id), []), key=lambda b: (b.expiry_date, b.id)
        ):
            b_avail = state.batch_rem.get(batch.id, 0)
            if b_avail <= 0 or batch.expiry_date <= as_of_date:
                continue
            max_safety = int(
                math.floor(
                    state.pair_usable_rem[(donor_fid, med.id)]
                    - risks[(donor_fid, med.id)].safety_stock
                )
            )
            max_store = max(0, rec_fac.storage_capacity_units - state.storage_used[rec_fac.id])
            upper = min(
                deficit, b_avail, surplus, state.vehicle_rem[donor_fid], max_safety, max_store
            )
            if upper <= 0:
                continue
            consumable = simulate_receiver_consumable_before_expiry(
                existing_batches=state.sim_batches[(rec_fac.id, med.id)],
                incoming_expiry_date=batch.expiry_date,
                incoming_qty=upper,
                arrival_date=arrival_date,
                daily_p50=rec_fc.daily_p50,
                as_of_date=as_of_date,
            )
            qty = min(upper, consumable)
            if qty <= 0:
                continue
            ctx = TransferCheckContext(
                donor=donor_fac,
                receiver=rec_fac,
                medicine=med,
                donor_batch=batch,
                donor_batch_available_qty=b_avail,
                donor_usable_stock=state.pair_usable_rem[(donor_fid, med.id)],
                donor_safety_stock=risks[(donor_fid, med.id)].safety_stock,
                donor_remaining_vehicle_capacity=state.vehicle_rem[donor_fid],
                receiver_existing_batches=state.sim_batches[(rec_fac.id, med.id)],
                receiver_total_storage_used=state.storage_used[rec_fac.id],
                receiver_forecast=rec_fc,
                receiver_risk=rec_risk,
                distance_km=dist_km,
                transit_hours=transit_h,
                quantity=qty,
                as_of_date=as_of_date,
            )
            if validate_transfer_constraints(ctx, config):
                continue
            b_exp = expiry_by_batch.get(batch.id)
            exp_ratio = min(1.0, (b_exp.units_at_risk / qty) if b_exp else 0.0)
            cov_ratio = min(1.0, qty / max(1, deficit))
            score = (
                config.score_weight_expiry * exp_ratio
                + config.score_weight_risk * cov_ratio
                - config.score_weight_distance
                * (dist_km / max(1.0, config.max_transfer_distance_km))
            )
            candidates.append((donor_fid, batch, qty, dist_km, transit_h, score))

    candidates.sort(key=lambda item: (-item[5], item[3], item[0], item[1].id))
    return candidates


def _build_candidate(
    *,
    donor: FacilityInput,
    rec_fac: FacilityInput,
    med: MedicineInput,
    batch: BatchInput,
    qty: int,
    dist_km: float,
    transit_h: float,
    score: float,
    rec_fc: ForecastResult,
    rec_lt: LeadTimeInput,
    rec_risk: StockoutRiskResult,
    existing_rec_batches: list[BatchInput],
    expiry_by_batch: dict[int, BatchExpiryResult],
    as_of_date: date,
    seed: int,
    proposal_idx: int,
    config: DomainConfig,
) -> tuple[TransferCandidate, StockoutRiskResult, list[BatchInput]]:
    arrival_offset = max(1, int(math.ceil(transit_h / 24.0 + config.dispatch_buffer_days)))
    arrival_date = as_of_date + timedelta(days=arrival_offset)
    inbound = BatchInput(
        id=-proposal_idx - 1,
        batch_code=f"INBOUND-{batch.batch_code}",
        facility_id=rec_fac.id,
        medicine_id=med.id,
        quantity_on_hand=qty,
        reserved_quantity=0,
        expiry_date=batch.expiry_date,
        received_date=arrival_date,
    )
    after_batches = [*existing_rec_batches, inbound]
    after_risk = evaluate_stockout_risk(
        forecast=rec_fc,
        batches=after_batches,
        lead_time=rec_lt,
        medicine=med,
        as_of_date=as_of_date,
        rng=np.random.default_rng(seed + rec_fac.id * 1000 + med.id),
        config=config,
    )
    b_exp = expiry_by_batch.get(batch.id)
    exp_at_risk = b_exp.units_at_risk if b_exp else 0
    exp_saved = min(qty, exp_at_risk)
    est_cost = round(
        dist_km * config.transfer_cost_per_km + qty * config.transfer_handling_cost_per_unit, 2
    )
    evidence = build_transfer_evidence(
        donor=donor,
        receiver=rec_fac,
        medicine=med,
        batch_code=batch.batch_code,
        quantity=qty,
        distance_km=dist_km,
        eta_hours=transit_h,
        receiver_forecast=rec_fc,
        receiver_lead_time=rec_lt,
        risk_before=rec_risk,
        risk_after=after_risk,
        expiry_units_at_risk=exp_at_risk,
        expiry_units_saved=exp_saved,
        config=config,
    )
    candidate = TransferCandidate(
        from_facility_id=donor.id,
        to_facility_id=rec_fac.id,
        medicine_id=med.id,
        batch_id=batch.id,
        quantity=qty,
        distance_km=round(dist_km, 2),
        eta_hours=round(transit_h, 2),
        remaining_shelf_life_on_arrival_days=(batch.expiry_date - arrival_date).days,
        estimated_cost=est_cost,
        risk_before=rec_risk.risk_level,
        risk_after=after_risk.risk_level,
        stockout_prob_before=rec_risk.stockout_probability or 0.0,
        stockout_prob_after=after_risk.stockout_probability or 0.0,
        expiry_units_rescued=exp_saved,
        expires_on_date=compute_proposal_expiry_date(
            as_of_date=as_of_date,
            receiver_risk=rec_risk,
            transit_hours=transit_h,
            batch_expiry_date=batch.expiry_date,
            config=config,
        ),
        composite_score=round(score, 4),
        evidence=evidence,
    )
    return candidate, after_risk, after_batches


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
    state = _init_state(
        facilities, medicines, batches_by_pair, forecasts, risks, as_of_date, config
    )
    shortage_pairs = sorted(
        [
            p
            for p, r in risks.items()
            if r.risk_level in (RiskLevel.CRITICAL, RiskLevel.HIGH)
            and forecasts[p].method != ForecastMethod.INSUFFICIENT_HISTORY
        ],
        key=lambda p: (
            -_RISK_PRIORITY[risks[p].risk_level],
            risks[p].days_to_stockout_p50 if risks[p].days_to_stockout_p50 is not None else 9999.0,
            -(risks[p].stockout_probability or 0.0),
            p[0],
            p[1],
        ),
    )

    proposals: list[TransferCandidate] = []
    for rec_fid, med_id in shortage_pairs:
        rec_fac, med = facilities[rec_fid], medicines[med_id]
        rec_fc, rec_lt, rec_risk = (
            forecasts[(rec_fid, med_id)],
            lead_times[(rec_fid, med_id)],
            risks[(rec_fid, med_id)],
        )
        target_cover = int(
            math.ceil(
                sum(rec_fc.daily_p50[: config.redistribution_horizon_days]) + rec_risk.safety_stock
            )
        )
        deficit = max(0, target_cover - state.pair_usable_rem.get((rec_fid, med_id), 0))
        if deficit <= 0:
            continue

        scored = _rank_donor_batches(
            rec_fac=rec_fac,
            med=med,
            deficit=deficit,
            facilities=facilities,
            batches_by_pair=batches_by_pair,
            state=state,
            risks=risks,
            expiry_by_batch=expiry_by_batch,
            distances=distances,
            rec_fc=rec_fc,
            rec_risk=rec_risk,
            as_of_date=as_of_date,
            config=config,
        )
        for donor_fid, batch, qty, dist_km, transit_h, score in scored:
            if deficit <= 0:
                break
            final_qty = min(
                qty,
                deficit,
                state.batch_rem.get(batch.id, 0),
                state.donor_surplus_rem.get((donor_fid, med_id), 0),
                state.vehicle_rem.get(donor_fid, 0),
                max(0, rec_fac.storage_capacity_units - state.storage_used[rec_fid]),
            )
            if final_qty <= 0:
                continue
            ctx = TransferCheckContext(
                donor=facilities[donor_fid],
                receiver=rec_fac,
                medicine=med,
                donor_batch=batch,
                donor_batch_available_qty=state.batch_rem[batch.id],
                donor_usable_stock=state.pair_usable_rem[(donor_fid, med_id)],
                donor_safety_stock=risks[(donor_fid, med_id)].safety_stock,
                donor_remaining_vehicle_capacity=state.vehicle_rem[donor_fid],
                receiver_existing_batches=state.sim_batches[(rec_fid, med_id)],
                receiver_total_storage_used=state.storage_used[rec_fid],
                receiver_forecast=rec_fc,
                receiver_risk=rec_risk,
                distance_km=dist_km,
                transit_hours=transit_h,
                quantity=final_qty,
                as_of_date=as_of_date,
            )
            if validate_transfer_constraints(ctx, config):
                continue
            cand, after_risk, after_batches = _build_candidate(
                donor=facilities[donor_fid],
                rec_fac=rec_fac,
                med=med,
                batch=batch,
                qty=final_qty,
                dist_km=dist_km,
                transit_h=transit_h,
                score=score,
                rec_fc=rec_fc,
                rec_lt=rec_lt,
                rec_risk=rec_risk,
                existing_rec_batches=state.sim_batches[(rec_fid, med_id)],
                expiry_by_batch=expiry_by_batch,
                as_of_date=as_of_date,
                seed=seed,
                proposal_idx=len(proposals),
                config=config,
            )
            proposals.append(cand)
            state.batch_rem[batch.id] -= final_qty
            state.pair_usable_rem[(donor_fid, med_id)] -= final_qty
            state.donor_surplus_rem[(donor_fid, med_id)] -= final_qty
            state.vehicle_rem[donor_fid] -= final_qty
            state.storage_used[rec_fid] += final_qty
            state.sim_batches[(rec_fid, med_id)] = after_batches
            rec_risk = after_risk
            deficit -= final_qty

    return proposals
