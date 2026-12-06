"""Post-redistribution intelligent procurement planning using the unified safety stock."""

from __future__ import annotations

import math
from datetime import date, timedelta

from app.domain.config import DEFAULT_DOMAIN_CONFIG, DomainConfig
from app.domain.depletion import compute_safety_stock
from app.domain.explainer import build_procurement_evidence
from app.domain.types import (
    FacilityInput,
    ForecastMethod,
    ForecastResult,
    LeadTimeInput,
    MedicineInput,
    ProcurementRecommendation,
    StockoutRiskResult,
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
    remaining_storage = {
        fid: max(0, fac.storage_capacity_units - storage_used_by_facility.get(fid, 0))
        for fid, fac in facilities.items()
    }
    ordered_pairs = sorted(
        risks.keys(),
        key=lambda p: (
            risks[p].days_to_stockout_p50 if risks[p].days_to_stockout_p50 is not None else 9999.0,
            p[0],
            p[1],
        ),
    )

    recommendations: list[ProcurementRecommendation] = []
    for fid, mid in ordered_pairs:
        fc = forecasts[(fid, mid)]
        risk = risks[(fid, mid)]
        if fc.method == ForecastMethod.INSUFFICIENT_HISTORY or fc.mean_daily_demand <= 1e-6:
            continue

        fac = facilities[fid]
        med = medicines[mid]
        lt = lead_times[(fid, mid)]
        approved_in = approved_inbound_by_pair.get((fid, mid), 0)

        safety_stock = compute_safety_stock(
            daily_demand_mean=fc.mean_daily_demand,
            daily_demand_std=fc.daily_residual_std,
            lead_time=lt,
            criticality=med.criticality,
            config=config,
        )
        lead_time_demand = fc.mean_daily_demand * lt.mean_lead_time_days
        reorder_point = round(lead_time_demand + safety_stock, 2)
        target_level = round(
            reorder_point + config.procurement_review_period_days * fc.mean_daily_demand, 2
        )
        net_position = risk.usable_stock + lt.on_order_quantity + approved_in
        if net_position > reorder_point:
            continue

        raw_qty = max(0.0, target_level - float(net_position))
        if raw_qty <= 0.0:
            continue

        rounded_qty = _round_to_moq_and_pack(raw_qty, med.moq, med.pack_size)
        shelf_cap = int(
            math.floor(
                fc.mean_daily_demand
                * med.shelf_life_days
                * config.procurement_shelf_life_utilization
            )
        )
        storage_cap = remaining_storage[fid]

        capped_shelf = False
        capped_storage = False
        final_qty = rounded_qty
        if shelf_cap > 0 and final_qty > shelf_cap:
            final_qty = _floor_to_pack(shelf_cap, med.pack_size)
            capped_shelf = True
        if final_qty > storage_cap:
            final_qty = _floor_to_pack(storage_cap, med.pack_size)
            capped_storage = True
        if final_qty <= 0:
            continue

        days_until_order = 0
        if risk.days_to_stockout_p50 is not None:
            days_until_order = max(
                0, int(math.floor(risk.days_to_stockout_p50 - lt.mean_lead_time_days))
            )
        order_by = as_of_date + timedelta(days=days_until_order)
        est_cost = round(final_qty * med.unit_cost, 2)
        reason = _build_reason(
            net_position=net_position,
            reorder_point=reorder_point,
            approved_in=approved_in,
            capped_shelf=capped_shelf,
            capped_storage=capped_storage,
        )
        evidence = build_procurement_evidence(
            facility=fac,
            medicine=med,
            forecast=fc,
            lead_time=lt,
            risk=risk,
            recommended_quantity=final_qty,
            reorder_point=reorder_point,
            net_position=net_position,
            approved_inbound=approved_in,
            order_by_str=order_by.isoformat(),
            estimated_cost=est_cost,
            config=config,
        )
        recommendations.append(
            ProcurementRecommendation(
                facility_id=fid,
                medicine_id=mid,
                recommended_quantity=final_qty,
                reorder_point=reorder_point,
                target_stock_level=target_level,
                net_stock_position=net_position,
                approved_inbound_transfers=approved_in,
                on_order_quantity=lt.on_order_quantity,
                order_by_date=order_by,
                urgency=risk.risk_level,
                estimated_cost=est_cost,
                capped_by_shelf_life=capped_shelf,
                capped_by_storage=capped_storage,
                reason=reason,
                evidence=evidence,
            )
        )
        remaining_storage[fid] = max(0, remaining_storage[fid] - final_qty)

    return recommendations


def _round_to_moq_and_pack(raw_qty: float, moq: int, pack_size: int) -> int:
    with_moq = max(raw_qty, float(moq))
    packs = int(math.ceil(with_moq / float(pack_size)))
    return max(pack_size, packs * pack_size)


def _floor_to_pack(cap_units: int, pack_size: int) -> int:
    if cap_units < pack_size:
        return max(0, cap_units)
    return (cap_units // pack_size) * pack_size


def _build_reason(
    *,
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
