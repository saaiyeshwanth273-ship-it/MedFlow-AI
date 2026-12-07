"""Ranked decision insight assembly and unambiguous dashboard KPI aggregation."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from app.domain.config import DomainConfig
from app.domain.explainer import StockoutEvidenceInput, build_stockout_evidence
from app.domain.types import (
    BatchExpiryResult,
    EvidenceBundle,
    FacilityInput,
    ForecastResult,
    LeadTimeInput,
    MedicineInput,
    ProcurementRecommendation,
    RankedAction,
    RiskLevel,
    StockoutRiskResult,
    TransferCandidate,
)

_PRIORITY_WEIGHTS: dict[RiskLevel, float] = {
    RiskLevel.CRITICAL: 100.0,
    RiskLevel.HIGH: 70.0,
    RiskLevel.UNKNOWN: 50.0,
    RiskLevel.MEDIUM: 30.0,
    RiskLevel.LOW: 5.0,
}


@dataclass(frozen=True)
class PersistedTransferSummary:
    """Summary of persisted APPROVED/COMPLETED/PROPOSED transfers for KPI & procurement math."""

    to_facility_id: int
    medicine_id: int
    quantity: int
    status: str
    risk_before: RiskLevel
    risk_after: RiskLevel
    expiry_units_rescued: int
    unit_cost: float


@dataclass(frozen=True)
class DecisionInsight:
    """Ranked explainable insight card surfaced in the Decision Insights view."""

    facility_id: int
    medicine_id: int
    facility_name: str
    medicine_name: str
    risk_level: RiskLevel
    priority_score: float
    evidence: EvidenceBundle


@dataclass(frozen=True)
class DashboardKpis:
    """Exact unambiguous KPI aggregates separating realized (approved/completed) vs proposed."""

    medicines_at_risk: int
    unknown_risk_items: int
    units_at_expiry_risk: int
    cost_at_expiry_risk: float
    wastage_avoided_units: int
    wastage_avoided_cost: float
    potential_wastage_avoided_units: int
    potential_wastage_avoided_cost: float
    stockouts_prevented: int
    potential_stockouts_prevented: int
    risk_counts: dict[str, int]


@dataclass(frozen=True)
class RankedInsightsInput:
    """Inputs for assembling and ranking explainable decision insights."""

    pairs: list[tuple[int, int]]
    fac_map: dict[int, FacilityInput]
    med_map: dict[int, MedicineInput]
    forecasts: dict[tuple[int, int], ForecastResult]
    stockout_risks: dict[tuple[int, int], StockoutRiskResult]
    lead_times: dict[tuple[int, int], LeadTimeInput]
    expiry_units_by_pair: dict[tuple[int, int], int]
    transfer_candidates: list[TransferCandidate]
    procurement_recs: list[ProcurementRecommendation]
    config: DomainConfig


@dataclass(frozen=True)
class _PairInsightInput:
    fac: FacilityInput
    med: MedicineInput
    fc: ForecastResult
    risk: StockoutRiskResult
    lt: LeadTimeInput
    exp_units: int
    actions: list[RankedAction]
    config: DomainConfig


def _build_pair_insight(inp: _PairInsightInput) -> DecisionInsight:
    evidence = build_stockout_evidence(
        StockoutEvidenceInput(
            facility=inp.fac,
            medicine=inp.med,
            forecast=inp.fc,
            lead_time=inp.lt,
            risk=inp.risk,
            expiry_units_at_risk=inp.exp_units,
            ranked_actions=tuple(inp.actions),
            config=inp.config,
        )
    )
    score = (
        _PRIORITY_WEIGHTS[inp.risk.risk_level]
        + (inp.risk.stockout_probability or 0.0) * 20.0
        + min(25.0, inp.exp_units * 0.2)
    )
    return DecisionInsight(
        inp.fac.id,
        inp.med.id,
        inp.fac.name,
        inp.med.generic_name,
        inp.risk.risk_level,
        round(score, 2),
        evidence,
    )


def build_ranked_insights(inp: RankedInsightsInput) -> list[DecisionInsight]:
    """Assemble and rank explainable decision insights by risk urgency and expiry impact."""
    transfers_for_rec: dict[tuple[int, int], list[TransferCandidate]] = defaultdict(list)
    for tc in inp.transfer_candidates:
        transfers_for_rec[(tc.to_facility_id, tc.medicine_id)].append(tc)
    proc_by_pair = {(p.facility_id, p.medicine_id): p for p in inp.procurement_recs}
    insights: list[DecisionInsight] = []
    for pair in inp.pairs:
        fid, mid = pair
        risk = inp.stockout_risks[pair]
        exp_units = inp.expiry_units_by_pair.get(pair, 0)
        if risk.risk_level == RiskLevel.LOW and exp_units == 0 and pair not in proc_by_pair:
            continue
        actions = _collect_ranked_actions(transfers_for_rec.get(pair, []), proc_by_pair.get(pair))
        pair_inp = _PairInsightInput(
            fac=inp.fac_map[fid],
            med=inp.med_map[mid],
            fc=inp.forecasts[pair],
            risk=risk,
            lt=inp.lead_times[pair],
            exp_units=exp_units,
            actions=actions,
            config=inp.config,
        )
        insights.append(_build_pair_insight(pair_inp))
    insights.sort(key=lambda x: (-x.priority_score, x.facility_id, x.medicine_id))
    return insights


def _collect_ranked_actions(
    transfers: list[TransferCandidate], proc: ProcurementRecommendation | None
) -> list[RankedAction]:
    actions: list[RankedAction] = []
    sources: list[tuple[RankedAction, ...]] = [tc.evidence.ranked_actions for tc in transfers]
    if proc is not None:
        sources.append(proc.evidence.ranked_actions)
    rank = 1
    for group in sources:
        for act in group:
            actions.append(
                RankedAction(
                    rank,
                    act.action_type,
                    act.summary,
                    act.risk_before,
                    act.risk_after,
                    act.stockout_prob_before,
                    act.stockout_prob_after,
                    act.expiry_units_saved,
                    act.wastage_cost_saved,
                )
            )
            rank += 1
    return actions


def _is_prevented(risk_before: RiskLevel, risk_after: RiskLevel) -> bool:
    return risk_before in (RiskLevel.CRITICAL, RiskLevel.HIGH) and risk_after in (
        RiskLevel.MEDIUM,
        RiskLevel.LOW,
    )


def _compute_potential_savings(
    proposed_persisted: list[PersistedTransferSummary],
    transfer_candidates: list[TransferCandidate],
    med_map: dict[int, MedicineInput],
) -> tuple[int, float, int]:
    if proposed_persisted:
        units = sum(t.expiry_units_rescued for t in proposed_persisted)
        cost = round(sum(t.expiry_units_rescued * t.unit_cost for t in proposed_persisted), 2)
        prev = len(
            {
                (t.to_facility_id, t.medicine_id)
                for t in proposed_persisted
                if _is_prevented(t.risk_before, t.risk_after)
            }
        )
        return units, cost, prev
    units = sum(tc.expiry_units_rescued for tc in transfer_candidates)
    cost = round(
        sum(
            tc.expiry_units_rescued * med_map[tc.medicine_id].unit_cost
            for tc in transfer_candidates
        ),
        2,
    )
    prev = len(
        {
            (tc.to_facility_id, tc.medicine_id)
            for tc in transfer_candidates
            if _is_prevented(tc.risk_before, tc.risk_after)
        }
    )
    return units, cost, prev


def aggregate_kpis(
    *,
    stockout_risks: dict[tuple[int, int], StockoutRiskResult],
    expiry_results: list[BatchExpiryResult],
    transfer_candidates: list[TransferCandidate],
    persisted_transfers: list[PersistedTransferSummary],
    med_map: dict[int, MedicineInput],
) -> DashboardKpis:
    """Compute exact dashboard KPIs cleanly separating approved/completed vs proposed savings."""
    counts: dict[str, int] = {lvl.value: 0 for lvl in RiskLevel}
    for r in stockout_risks.values():
        counts[r.risk_level.value] += 1
    usable_exp = [e for e in expiry_results if e.days_to_expiry > 0]
    realized = [t for t in persisted_transfers if t.status in ("APPROVED", "COMPLETED")]
    prevented = {
        (t.to_facility_id, t.medicine_id)
        for t in realized
        if _is_prevented(t.risk_before, t.risk_after)
    }
    proposed = [t for t in persisted_transfers if t.status == "PROPOSED"]
    pot_units, pot_cost, pot_prev = _compute_potential_savings(
        proposed, transfer_candidates, med_map
    )
    return DashboardKpis(
        medicines_at_risk=counts[RiskLevel.CRITICAL.value] + counts[RiskLevel.HIGH.value],
        unknown_risk_items=counts[RiskLevel.UNKNOWN.value],
        units_at_expiry_risk=sum(e.units_at_risk for e in usable_exp),
        cost_at_expiry_risk=round(sum(e.cost_at_risk for e in usable_exp), 2),
        wastage_avoided_units=sum(t.expiry_units_rescued for t in realized),
        wastage_avoided_cost=round(sum(t.expiry_units_rescued * t.unit_cost for t in realized), 2),
        potential_wastage_avoided_units=pot_units,
        potential_wastage_avoided_cost=pot_cost,
        stockouts_prevented=len(prevented),
        potential_stockouts_prevented=pot_prev,
        risk_counts=counts,
    )


def compute_approved_inbound_and_storage(
    transfers: list[PersistedTransferSummary],
    stockout_risks: dict[tuple[int, int], StockoutRiskResult],
) -> tuple[dict[tuple[int, int], int], dict[int, int]]:
    """Aggregate approved inbound transfer units per pair and usable storage per facility."""
    approved_inbound: dict[tuple[int, int], int] = defaultdict(int)
    for tr in transfers:
        if tr.status == "APPROVED":
            approved_inbound[(tr.to_facility_id, tr.medicine_id)] += tr.quantity
    storage_used: dict[int, int] = defaultdict(int)
    for (fid, _mid), risk in stockout_risks.items():
        storage_used[fid] += risk.usable_stock
    return approved_inbound, storage_used
