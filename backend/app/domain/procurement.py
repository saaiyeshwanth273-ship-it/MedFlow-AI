"""Post-redistribution intelligent procurement planning using the unified safety stock."""

from __future__ import annotations

import math
from datetime import date, timedelta

from app.domain.config import DEFAULT_DOMAIN_CONFIG, DomainConfig
from app.domain.depletion import compute_safety_stock
from app.domain.explainer import build_procurement_evidence
from app.domain.types import (
    EvidenceBundle,
    FacilityInput,
    ForecastMethod,
    ForecastResult,
    LeadTimeInput,
    MedicineInput,
    ProcurementRecommendation,
    StockoutRiskResult,
)


def _compute_capped_quantity(
    raw_qty: float,
    fc: ForecastResult,
    med: MedicineInput,
    storage_cap: int,
    config: DomainConfig,
) -> tuple[int, bool, bool]:
    qty = _round_to_moq_and_pack(raw_qty, med.moq, med.pack_size)
    shelf_cap = int(
        math.floor(
            fc.mean_daily_demand * med.shelf_life_days * config.procurement_shelf_life_utilization
        )
    )
    capped_shelf = False
    capped_storage = False
    if shelf_cap > 0 and qty > shelf_cap:
        qty = _floor_to_pack(shelf_cap, med.pack_size)
        capped_shelf = True
    if qty > storage_cap:
        qty = _floor_to_pack(storage_cap, med.pack_size)
        capped_storage = True
    return qty, capped_shelf, capped_storage


def _assemble_recommendation(
    fac: FacilityInput,
    med: MedicineInput,
    fc: ForecastResult,
    risk: StockoutRiskResult,
    lt: LeadTimeInput,
    qty_info: tuple[int, bool, bool],
    levels: tuple[float, float, int, int],
    as_of_date: date,
    config: DomainConfig,
) -> ProcurementRecommendation:
    final_qty, cap_shelf, cap_store = qty_info
    rop, _target, net_pos, approved_in = levels
    days_wait = (
        max(0, int(math.floor(risk.days_to_stockout_p50 - lt.mean_lead_time_days)))
        if risk.days_to_stockout_p50 is not None
        else 0
    )
    order_by = as_of_date + timedelta(days=days_wait)
    est_cost = round(final_qty * med.unit_cost, 2)
    evidence = build_procurement_evidence(
        facility=fac,
        medicine=med,
        forecast=fc,
        lead_time=lt,
        risk=risk,
        recommended_quantity=final_qty,
        reorder_point=rop,
        net_position=net_pos,
        approved_inbound=approved_in,
        order_by_str=order_by.isoformat(),
        estimated_cost=est_cost,
        config=config,
    )
    reason = _build_reason(net_pos, rop, approved_in, cap_shelf, cap_store)
    return _make_recommendation(
        fac, med, qty_info, levels, lt, (order_by, risk, est_cost, reason, evidence)
    )


def _make_recommendation(
    fac: FacilityInput,
    med: MedicineInput,
    qty_info: tuple[int, bool, bool],
    levels: tuple[float, float, int, int],
    lt: LeadTimeInput,
    meta: tuple[date, StockoutRiskResult, float, str, EvidenceBundle],
) -> ProcurementRecommendation:
    final_qty, cap_shelf, cap_store = qty_info
    rop, target, net_pos, approved_in = levels
    order_by, risk, est_cost, reason, evidence = meta
    return ProcurementRecommendation(
        fac.id,
        med.id,
        final_qty,
        rop,
        target,
        net_pos,
        approved_in,
        lt.on_order_quantity,
        order_by,
        risk.risk_level,
        est_cost,
        cap_shelf,
        cap_store,
        reason,
        evidence,
    )


def _build_pair_recommendation(
    fac: FacilityInput,
    med: MedicineInput,
    fc: ForecastResult,
    risk: StockoutRiskResult,
    lt: LeadTimeInput,
    approved_in: int,
    storage_cap: int,
    as_of_date: date,
    config: DomainConfig,
) -> ProcurementRecommendation | None:
    if fc.method == ForecastMethod.INSUFFICIENT_HISTORY or fc.mean_daily_demand <= 1e-6:
        return None
    safety = compute_safety_stock(
        daily_demand_mean=fc.mean_daily_demand,
        daily_demand_std=fc.daily_residual_std,
        lead_time=lt,
        criticality=med.criticality,
        config=config,
    )
    rop = round(fc.mean_daily_demand * lt.mean_lead_time_days + safety, 2)
    target = round(rop + config.procurement_review_period_days * fc.mean_daily_demand, 2)
    net_pos = risk.usable_stock + lt.on_order_quantity + approved_in
    if net_pos > rop or target <= float(net_pos):
        return None
    qty_info = _compute_capped_quantity(target - float(net_pos), fc, med, storage_cap, config)
    if qty_info[0] <= 0:
        return None
    return _assemble_recommendation(
        fac, med, fc, risk, lt, qty_info, (rop, target, net_pos, approved_in), as_of_date, config
    )


def plan_procurement(
    *,
    facilities: dict[int, FacilityInput],
    medicines: dict[int, MedicineInput],
    forecasts: dict[tuple[int, int], ForecastResult],
    risks: dict[tuple[int, int], StockoutRiskResult],
    lead_times: dict[tuple[int, int], LeadTimeInput],
    approved_inbound_by_pair: dict[tuple[int, int], int],
    storage_used_by_facility: dict[int, int],
    as_of_date: date,
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG,
) -> list[ProcurementRecommendation]:
    """Compute procurement recommendations strictly AFTER accounting for approved transfers."""
    rem_storage = {
        fid: max(0, fac.storage_capacity_units - storage_used_by_facility.get(fid, 0))
        for fid, fac in facilities.items()
    }
    ordered = sorted(
        risks.keys(),
        key=lambda p: (risks[p].days_to_stockout_p50 or 9999.0, p[0], p[1]),
    )
    recs: list[ProcurementRecommendation] = []
    for fid, mid in ordered:
        rec = _build_pair_recommendation(
            facilities[fid],
            medicines[mid],
            forecasts[(fid, mid)],
            risks[(fid, mid)],
            lead_times[(fid, mid)],
            approved_inbound_by_pair.get((fid, mid), 0),
            rem_storage[fid],
            as_of_date,
            config,
        )
        if rec is not None:
            recs.append(rec)
            rem_storage[fid] = max(0, rem_storage[fid] - rec.recommended_quantity)
    return recs


def _round_to_moq_and_pack(raw_qty: float, moq: int, pack_size: int) -> int:
    with_moq = max(raw_qty, float(moq))
    packs = int(math.ceil(with_moq / float(pack_size)))
    return max(pack_size, packs * pack_size)


def _floor_to_pack(cap_units: int, pack_size: int) -> int:
    if cap_units < pack_size:
        return max(0, cap_units)
    return (cap_units // pack_size) * pack_size


def _build_reason(
    net_position: int,
    reorder_point: float,
    approved_in: int,
    capped_shelf: bool,
    capped_storage: bool,
) -> str:
    parts = [
        f"Net stock ({net_position}) is below reorder point ({reorder_point:.1f}) "
        f"after {approved_in} approved inbound transfer units."
    ]
    if capped_shelf:
        parts.append("Quantity capped by shelf-life consumability.")
    if capped_storage:
        parts.append("Quantity capped by facility storage capacity.")
    return " ".join(parts)
