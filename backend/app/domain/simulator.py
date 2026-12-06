"""Deterministic 10x30 regional network generator (re-exports canonical Demo helpers)."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np

from app.domain.catalog import MAIN_FACILITY_SPECS, MAIN_MEDICINE_SPECS
from app.domain.config import DEFAULT_DOMAIN_CONFIG, DomainConfig
from app.domain.simulator_demo import (
    SimulatedScenarioData,
    build_distance_matrix,
    generate_demo_scenario,
    haversine_road_distance,
)
from app.domain.types import (
    BatchInput,
    ConsumptionPoint,
    FacilityInput,
    LeadTimeInput,
    MedicineInput,
)
from app.domain.validation import validate_network_inputs

__all__ = [
    "SimulatedScenarioData",
    "build_distance_matrix",
    "generate_demo_scenario",
    "generate_main_network",
    "haversine_road_distance",
]

_WEEKLY_PATTERN = (1.15, 1.10, 1.05, 1.05, 1.08, 0.85, 0.72)


def generate_main_network(
    *,
    as_of_date: date,
    seed: int = 42,
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG,
) -> SimulatedScenarioData:
    """Generate 10 facilities x 30 medicines with seasonality, spikes, & intermittent demand."""
    rng = np.random.default_rng(seed + 100)
    facilities = [
        FacilityInput(i + 1, c, n, ft, lat, lon, st, cc, vc)
        for i, (c, n, ft, lat, lon, st, cc, vc) in enumerate(MAIN_FACILITY_SPECS)
    ]
    medicines = [
        MedicineInput(i + 1, c, n, u, pk, mq, sl, cc, uc, cr)
        for i, (c, n, u, pk, mq, sl, cc, uc, cr, _base) in enumerate(MAIN_MEDICINE_SPECS)
    ]
    base_rates = {i + 1: spec[9] for i, spec in enumerate(MAIN_MEDICINE_SPECS)}
    fac_scale = {"DISTRICT_HOSPITAL": 1.6, "CHC": 1.0, "PHC": 0.55}

    batches: list[BatchInput] = []
    consumption: dict[tuple[int, int], list[ConsumptionPoint]] = {}
    lead_times: dict[tuple[int, int], LeadTimeInput] = {}
    next_batch_id = 1

    for fac in facilities:
        scale = fac_scale[fac.facility_type]
        for med in medicines:
            if med.requires_cold_chain and not fac.has_cold_chain:
                continue
            pair = (fac.id, med.id)
            consumption[pair] = _generate_series_points(
                base_rate=base_rates[med.id] * scale,
                as_of_date=as_of_date,
                rng=rng,
                lookback=config.history_lookback_days,
                is_short_unknown=fac.id == 10 and med.id in (29, 30),
                is_short_ewma=fac.id == 9 and med.id in (19, 24),
                is_intermittent=med.id >= 26,
                has_spike=med.id in (1, 2, 3, 6) and fac.id in (3, 7, 8),
            )
            est_daily = max(0.3, base_rates[med.id] * scale)
            pair_batches, next_batch_id = _generate_pair_batches(
                fac=fac,
                med=med,
                est_daily=est_daily,
                as_of_date=as_of_date,
                rng=rng,
                start_batch_id=next_batch_id,
            )
            batches.extend(pair_batches)
            lead_times[pair] = _generate_lead_time(fac.id, med.id, est_daily, as_of_date, rng)

    distances = build_distance_matrix(facilities, config)
    validate_network_inputs(
        facilities=facilities,
        medicines=medicines,
        batches=batches,
        consumption_by_pair=consumption,
        lead_times=lead_times,
        as_of_date=as_of_date,
    )
    return SimulatedScenarioData(
        scenario_key="main",
        as_of_date=as_of_date,
        seed_value=seed,
        facilities=facilities,
        medicines=medicines,
        batches=batches,
        consumption_by_pair=consumption,
        lead_times=lead_times,
        distances=distances,
    )


def _generate_lead_time(
    fid: int, mid: int, est_daily: float, as_of_date: date, rng: np.random.Generator
) -> LeadTimeInput:
    mean_lt = float(round(rng.uniform(5.0, 12.0), 1))
    std_lt = float(round(rng.uniform(1.0, 2.8), 1))
    has_on_order = (fid + mid) % 5 == 0
    on_order = int(round(est_daily * 12.0)) if has_on_order else 0
    exp_del = as_of_date + timedelta(days=int(round(mean_lt))) if has_on_order else None
    return LeadTimeInput(fid, mid, mean_lt, std_lt, on_order, exp_del)


def _generate_series_points(
    *,
    base_rate: float,
    as_of_date: date,
    rng: np.random.Generator,
    lookback: int,
    is_short_unknown: bool,
    is_short_ewma: bool,
    is_intermittent: bool,
    has_spike: bool,
) -> list[ConsumptionPoint]:
    span = 4 if is_short_unknown else (18 if is_short_ewma else lookback)
    trend_slope = float(rng.uniform(-0.0008, 0.0018))
    pts: list[ConsumptionPoint] = []
    for offset in range(span):
        day = as_of_date - timedelta(days=span - 1 - offset)
        if 1 < offset < span - 2 and span >= 28 and float(rng.random()) < 0.025:
            continue
        if is_intermittent:
            qty = (
                0.0
                if float(rng.random()) < 0.65
                else float(max(1.0, round(rng.gamma(2.0, max(0.5, base_rate * 1.4)), 1)))
            )
        else:
            season = _WEEKLY_PATTERN[day.weekday()]
            trend_mult = max(0.5, 1.0 + trend_slope * offset)
            spike = 1.65 if (has_spike and span - 20 <= offset <= span - 6) else 1.0
            mean_val = base_rate * season * trend_mult * spike
            qty = float(max(0.0, round(rng.normal(mean_val, max(0.15, mean_val * 0.14)), 2)))
        pts.append(ConsumptionPoint(consumption_date=day, quantity_consumed=qty))
    return pts


def _generate_pair_batches(
    *,
    fac: FacilityInput,
    med: MedicineInput,
    est_daily: float,
    as_of_date: date,
    rng: np.random.Generator,
    start_batch_id: int,
) -> tuple[list[BatchInput], int]:
    out: list[BatchInput] = []
    bid = start_batch_id
    is_tight = (fac.facility_type == "PHC" and med.id % 3 == 1) or (
        fac.id in (3, 4) and med.id in (1, 3, 4, 9)
    )
    is_surplus = fac.facility_type == "DISTRICT_HOSPITAL" or (fac.id == 6 and med.id % 2 == 1)

    if is_tight:
        qty = max(3, int(round(est_daily * float(rng.uniform(3.2, 6.5)))))
        out.append(
            BatchInput(
                bid,
                f"{fac.code}-{med.code}-B1",
                fac.id,
                med.id,
                qty,
                0,
                as_of_date + timedelta(days=int(rng.integers(60, 150))),
                as_of_date - timedelta(days=25),
            )
        )
        bid += 1
    elif is_surplus:
        near_qty = max(15, int(round(est_daily * float(rng.uniform(42.0, 62.0)))))
        long_qty = max(20, int(round(est_daily * float(rng.uniform(35.0, 55.0)))))
        out.append(
            BatchInput(
                bid,
                f"{fac.code}-{med.code}-B1",
                fac.id,
                med.id,
                near_qty,
                0,
                as_of_date + timedelta(days=int(rng.integers(26, 42))),
                as_of_date - timedelta(days=60),
            )
        )
        bid += 1
        out.append(
            BatchInput(
                bid,
                f"{fac.code}-{med.code}-B2",
                fac.id,
                med.id,
                long_qty,
                0,
                as_of_date + timedelta(days=min(med.shelf_life_days, 165)),
                as_of_date - timedelta(days=15),
            )
        )
        bid += 1
    else:
        qty = max(8, int(round(est_daily * float(rng.uniform(18.0, 32.0)))))
        out.append(
            BatchInput(
                bid,
                f"{fac.code}-{med.code}-B1",
                fac.id,
                med.id,
                qty,
                0,
                as_of_date + timedelta(days=int(rng.integers(70, 160))),
                as_of_date - timedelta(days=20),
            )
        )
        bid += 1

    if (fac.id + med.id) % 11 == 0:
        out.append(
            BatchInput(
                bid,
                f"{fac.code}-{med.code}-EXP",
                fac.id,
                med.id,
                max(5, int(round(est_daily * 3.0))),
                0,
                as_of_date - timedelta(days=5),
                as_of_date - timedelta(days=120),
            )
        )
        bid += 1
    return out, bid
