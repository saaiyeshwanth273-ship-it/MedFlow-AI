"""Distance matrix helper and canonical A/B/C x X/Y/Z Demo Scenario generator."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

from app.domain.catalog import DEMO_FACILITY_SPECS, DEMO_MEDICINE_SPECS
from app.domain.config import DEFAULT_DOMAIN_CONFIG, DomainConfig
from app.domain.types import (
    BatchInput,
    ConsumptionPoint,
    FacilityInput,
    LeadTimeInput,
    MedicineInput,
)
from app.domain.validation import validate_network_inputs

_EARTH_RADIUS_KM = 6371.0


@dataclass(frozen=True)
class SimulatedScenarioData:
    """Complete validated dataset ready for persistence or direct domain analysis."""

    scenario_key: str
    as_of_date: date
    seed_value: int
    facilities: list[FacilityInput]
    medicines: list[MedicineInput]
    batches: list[BatchInput]
    consumption_by_pair: dict[tuple[int, int], list[ConsumptionPoint]]
    lead_times: dict[tuple[int, int], LeadTimeInput]
    distances: dict[tuple[int, int], tuple[float, float]]


def haversine_road_distance(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG,
) -> tuple[float, float]:
    """Compute haversine * road_factor km and transit hours at assumed road speed."""
    if abs(lat1 - lat2) < 1e-9 and abs(lon1 - lon2) < 1e-9:
        return 0.0, 0.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2.0) ** 2
    straight_km = 2.0 * _EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))
    road_km = round(straight_km * config.road_distance_factor, 2)
    transit_hours = round(road_km / config.assumed_road_speed_kmh, 2)
    return road_km, transit_hours


def build_distance_matrix(
    facilities: list[FacilityInput], config: DomainConfig = DEFAULT_DOMAIN_CONFIG
) -> dict[tuple[int, int], tuple[float, float]]:
    """Build pairwise road distance and transit time matrix for all facilities."""
    return {
        (src.id, dst.id): haversine_road_distance(
            src.latitude, src.longitude, dst.latitude, dst.longitude, config
        )
        for src in facilities
        for dst in facilities
    }


def generate_demo_scenario(
    *,
    as_of_date: date,
    seed: int = 42,
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG,
) -> SimulatedScenarioData:
    """Reproduce the exact A/B/C x X/Y/Z problem statement with calibrated consumption."""
    rng = np.random.default_rng(seed)
    facilities = [
        FacilityInput(i + 1, c, n, ft, lat, lon, st, cc, vc)
        for i, (c, n, ft, lat, lon, st, cc, vc) in enumerate(DEMO_FACILITY_SPECS)
    ]
    medicines = [
        MedicineInput(i + 1, c, n, u, pk, mq, sl, cc, uc, cr)
        for i, (c, n, u, pk, mq, sl, cc, uc, cr) in enumerate(DEMO_MEDICINE_SPECS)
    ]
    batch_specs: tuple[tuple[int, int, str, int, int], ...] = (
        (1, 1, "DEMO-A-X-01", 5, 90),
        (2, 1, "DEMO-B-X-01", 60, 35),
        (2, 1, "DEMO-B-X-02", 40, 150),
        (3, 1, "DEMO-C-X-01", 20, 110),
        (1, 2, "DEMO-A-Y-01", 50, 38),
        (1, 2, "DEMO-A-Y-02", 30, 140),
        (2, 2, "DEMO-B-Y-01", 10, 95),
        (3, 2, "DEMO-C-Y-01", 15, 100),
        (1, 3, "DEMO-A-Z-01", 20, 105),
        (2, 3, "DEMO-B-Z-01", 15, 90),
        (3, 3, "DEMO-C-Z-01", 75, 36),
        (3, 3, "DEMO-C-Z-02", 45, 155),
    )
    batches = [
        BatchInput(
            id=idx + 1,
            batch_code=code,
            facility_id=fid,
            medicine_id=mid,
            quantity_on_hand=qty,
            reserved_quantity=0,
            expiry_date=as_of_date + timedelta(days=exp_d),
            received_date=as_of_date - timedelta(days=30),
        )
        for idx, (fid, mid, code, qty, exp_d) in enumerate(batch_specs)
    ]

    rates: dict[tuple[int, int], float] = {
        (1, 1): 1.25,
        (2, 1): 1.00,
        (3, 1): 1.00,
        (1, 2): 0.90,
        (2, 2): 2.00,
        (3, 2): 1.20,
        (1, 3): 1.10,
        (2, 3): 2.50,
        (3, 3): 1.10,
    }
    consumption: dict[tuple[int, int], list[ConsumptionPoint]] = {}
    lead_times: dict[tuple[int, int], LeadTimeInput] = {}

    for fid in (1, 2, 3):
        for mid in (1, 2, 3):
            base = rates[(fid, mid)]
            pts = [
                ConsumptionPoint(
                    consumption_date=(
                        day := as_of_date - timedelta(days=config.history_lookback_days - 1 - d_idx)
                    ),
                    quantity_consumed=max(
                        0.2,
                        round(
                            base * (1.0 + 0.05 * math.sin(2.0 * math.pi * day.weekday() / 7.0))
                            + float(rng.normal(0.0, base * 0.06)),
                            2,
                        ),
                    ),
                )
                for d_idx in range(config.history_lookback_days)
            ]
            consumption[(fid, mid)] = pts
            lead_times[(fid, mid)] = LeadTimeInput(fid, mid, 10.0, 1.5, 0, None)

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
        scenario_key="demo",
        as_of_date=as_of_date,
        seed_value=seed,
        facilities=facilities,
        medicines=medicines,
        batches=batches,
        consumption_by_pair=consumption,
        lead_times=lead_times,
        distances=distances,
    )
