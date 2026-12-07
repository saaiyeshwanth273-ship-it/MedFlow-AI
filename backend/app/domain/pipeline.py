"""Pure 7-stage deterministic intelligence pipeline anchored at persisted as_of_date."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date

import numpy as np

from app.domain.config import DEFAULT_DOMAIN_CONFIG, DomainConfig
from app.domain.depletion import evaluate_stockout_risk
from app.domain.expiry import evaluate_batch_expiry
from app.domain.forecasting import forecast_all_series
from app.domain.insights_kpi import (
    DashboardKpis,
    DecisionInsight,
    PersistedTransferSummary,
    aggregate_kpis,
    build_ranked_insights,
    compute_approved_inbound_and_storage,
)
from app.domain.procurement import plan_procurement
from app.domain.redistribution import compute_donor_surplus, optimize_redistribution
from app.domain.types import (
    BatchExpiryResult,
    BatchInput,
    ConsumptionPoint,
    FacilityInput,
    ForecastResult,
    LeadTimeInput,
    MedicineInput,
    ProcurementRecommendation,
    StockoutRiskResult,
    TransferCandidate,
)
from app.domain.validation import validate_network_inputs

__all__ = [
    "DashboardKpis",
    "DecisionInsight",
    "PersistedTransferSummary",
    "PipelineSnapshot",
    "run_network_pipeline",
]


@dataclass(frozen=True)
class PipelineSnapshot:
    """Full immutable output of the deterministic 7-stage network intelligence pipeline."""

    as_of_date: date
    forecasts: dict[tuple[int, int], ForecastResult]
    stockout_risks: dict[tuple[int, int], StockoutRiskResult]
    expiry_results: list[BatchExpiryResult]
    transfer_candidates: list[TransferCandidate]
    procurement_recommendations: list[ProcurementRecommendation]
    insights: list[DecisionInsight]
    kpis: DashboardKpis


def _group_batches(batches: list[BatchInput]) -> dict[tuple[int, int], list[BatchInput]]:
    grouped: dict[tuple[int, int], list[BatchInput]] = defaultdict(list)
    for batch in batches:
        grouped[(batch.facility_id, batch.medicine_id)].append(batch)
    return grouped


def _evaluate_risk_stage(
    pairs: list[tuple[int, int]],
    forecasts: dict[tuple[int, int], ForecastResult],
    batches_by_pair: dict[tuple[int, int], list[BatchInput]],
    lead_times: dict[tuple[int, int], LeadTimeInput],
    med_map: dict[int, MedicineInput],
    as_of_date: date,
    seed: int,
    config: DomainConfig,
) -> dict[tuple[int, int], StockoutRiskResult]:
    return {
        pair: evaluate_stockout_risk(
            forecast=forecasts[pair],
            batches=batches_by_pair.get(pair, []),
            lead_time=lead_times[pair],
            medicine=med_map[pair[1]],
            as_of_date=as_of_date,
            rng=np.random.default_rng(seed + pair[0] * 1009 + pair[1] * 37),
            config=config,
        )
        for pair in pairs
    }


def _evaluate_expiry_stage(
    pairs: list[tuple[int, int]],
    batches_by_pair: dict[tuple[int, int], list[BatchInput]],
    forecasts: dict[tuple[int, int], ForecastResult],
    stockout_risks: dict[tuple[int, int], StockoutRiskResult],
    med_map: dict[int, MedicineInput],
    as_of_date: date,
    config: DomainConfig,
) -> tuple[list[BatchExpiryResult], dict[int, BatchExpiryResult], dict[tuple[int, int], int]]:
    expiry_results: list[BatchExpiryResult] = []
    expiry_by_batch: dict[int, BatchExpiryResult] = {}
    expiry_units_by_pair: dict[tuple[int, int], int] = defaultdict(int)
    for pair in pairs:
        risk = stockout_risks[pair]
        surplus = compute_donor_surplus(
            usable_stock=risk.usable_stock,
            forecast=forecasts[pair],
            safety_stock=risk.safety_stock,
            config=config,
        )
        pair_expiry = evaluate_batch_expiry(
            batches=batches_by_pair.get(pair, []),
            forecast=forecasts[pair],
            medicine=med_map[pair[1]],
            as_of_date=as_of_date,
            donor_has_surplus=surplus > 0,
            config=config,
        )
        expiry_results.extend(pair_expiry)
        for item in pair_expiry:
            expiry_by_batch[item.batch_id] = item
            if item.days_to_expiry > 0:
                expiry_units_by_pair[pair] += item.units_at_risk
    return expiry_results, expiry_by_batch, expiry_units_by_pair


@dataclass(frozen=True)
class _PipelineInputs:
    facilities: list[FacilityInput]
    medicines: list[MedicineInput]
    batches: list[BatchInput]
    consumption_by_pair: dict[tuple[int, int], list[ConsumptionPoint]]
    lead_times: dict[tuple[int, int], LeadTimeInput]
    distances: dict[tuple[int, int], tuple[float, float]]
    as_of_date: date
    seed: int
    transfers: list[PersistedTransferSummary]
    config: DomainConfig


@dataclass(frozen=True)
class _PipelineState:
    inp: _PipelineInputs
    pairs: list[tuple[int, int]]
    fac_map: dict[int, FacilityInput]
    med_map: dict[int, MedicineInput]
    batches_by_pair: dict[tuple[int, int], list[BatchInput]]
    forecasts: dict[tuple[int, int], ForecastResult]
    risks: dict[tuple[int, int], StockoutRiskResult]


def _run_insights_and_kpis(
    st: _PipelineState,
    expiry_res: list[BatchExpiryResult],
    expiry_by_pair: dict[tuple[int, int], int],
    candidates: list[TransferCandidate],
    procurement: list[ProcurementRecommendation],
) -> PipelineSnapshot:
    insights = build_ranked_insights(
        pairs=st.pairs,
        fac_map=st.fac_map,
        med_map=st.med_map,
        forecasts=st.forecasts,
        stockout_risks=st.risks,
        lead_times=st.inp.lead_times,
        expiry_units_by_pair=expiry_by_pair,
        transfer_candidates=candidates,
        procurement_recs=procurement,
        config=st.inp.config,
    )
    kpis = aggregate_kpis(
        stockout_risks=st.risks,
        expiry_results=expiry_res,
        transfer_candidates=candidates,
        persisted_transfers=st.inp.transfers,
        med_map=st.med_map,
    )
    return PipelineSnapshot(
        st.inp.as_of_date,
        st.forecasts,
        st.risks,
        expiry_res,
        candidates,
        procurement,
        insights,
        kpis,
    )


def _run_post_expiry_stages(
    st: _PipelineState,
    expiry_bundle: tuple[
        list[BatchExpiryResult], dict[int, BatchExpiryResult], dict[tuple[int, int], int]
    ],
) -> PipelineSnapshot:
    expiry_res, expiry_by_batch, expiry_by_pair = expiry_bundle
    candidates = optimize_redistribution(
        facilities=st.fac_map,
        medicines=st.med_map,
        batches_by_pair=st.batches_by_pair,
        forecasts=st.forecasts,
        risks=st.risks,
        expiry_by_batch=expiry_by_batch,
        lead_times=st.inp.lead_times,
        distances=st.inp.distances,
        as_of_date=st.inp.as_of_date,
        seed=st.inp.seed,
        config=st.inp.config,
    )
    approved_in, storage_used = compute_approved_inbound_and_storage(st.inp.transfers, st.risks)
    procurement = plan_procurement(
        facilities=st.fac_map,
        medicines=st.med_map,
        forecasts=st.forecasts,
        risks=st.risks,
        lead_times=st.inp.lead_times,
        approved_inbound_by_pair=approved_in,
        storage_used_by_facility=storage_used,
        as_of_date=st.inp.as_of_date,
        config=st.inp.config,
    )
    return _run_insights_and_kpis(st, expiry_res, expiry_by_pair, candidates, procurement)


def _run_forecast_risk_expiry(
    inp: _PipelineInputs,
) -> tuple[
    _PipelineState,
    tuple[list[BatchExpiryResult], dict[int, BatchExpiryResult], dict[tuple[int, int], int]],
]:
    fac_map, med_map = {f.id: f for f in inp.facilities}, {m.id: m for m in inp.medicines}
    pairs = [
        (f.id, m.id)
        for f in inp.facilities
        for m in inp.medicines
        if (f.id, m.id) in inp.lead_times
    ]
    batches_by_pair = _group_batches(inp.batches)
    forecasts = forecast_all_series(
        pairs=pairs,
        consumption_by_pair=inp.consumption_by_pair,
        as_of_date=inp.as_of_date,
        rng=np.random.default_rng(inp.seed + 11),
        config=inp.config,
    )
    risks = _evaluate_risk_stage(
        pairs,
        forecasts,
        batches_by_pair,
        inp.lead_times,
        med_map,
        inp.as_of_date,
        inp.seed,
        inp.config,
    )
    expiry = _evaluate_expiry_stage(
        pairs, batches_by_pair, forecasts, risks, med_map, inp.as_of_date, inp.config
    )
    return _PipelineState(inp, pairs, fac_map, med_map, batches_by_pair, forecasts, risks), expiry


def run_network_pipeline(
    *,
    facilities: list[FacilityInput],
    medicines: list[MedicineInput],
    batches: list[BatchInput],
    consumption_by_pair: dict[tuple[int, int], list[ConsumptionPoint]],
    lead_times: dict[tuple[int, int], LeadTimeInput],
    distances: dict[tuple[int, int], tuple[float, float]],
    as_of_date: date,
    seed: int,
    persisted_transfers: list[PersistedTransferSummary] | None = None,
    config: DomainConfig = DEFAULT_DOMAIN_CONFIG,
) -> PipelineSnapshot:
    """Execute the strict 7-stage analytical pipeline anchored at persisted as_of_date."""
    validate_network_inputs(
        facilities=facilities,
        medicines=medicines,
        batches=batches,
        consumption_by_pair=consumption_by_pair,
        lead_times=lead_times,
        as_of_date=as_of_date,
    )
    inp = _PipelineInputs(
        facilities,
        medicines,
        batches,
        consumption_by_pair,
        lead_times,
        distances,
        as_of_date,
        seed,
        persisted_transfers or [],
        config,
    )
    state, expiry_bundle = _run_forecast_risk_expiry(inp)
    return _run_post_expiry_stages(state, expiry_bundle)
