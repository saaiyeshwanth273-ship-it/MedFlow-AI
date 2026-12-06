"""Ranked decision insight assembly and unambiguous dashboard KPI aggregation."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from app.domain.config import DomainConfig
from app.domain.explainer import build_stockout_evidence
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


def build_ranked_insights(
    *,
    pairs: list[tuple[int, int]],
    fac_map: dict[int, FacilityInput],
    med_map: dict[int, MedicineInput],
    forecasts: dict[tuple[int, int], ForecastResult],
    stockout_risks: dict[tuple[int, int], StockoutRiskResult],
    lead_times: dict[tuple[int, int], LeadTimeInput],
    expiry_units_by_pair: dict[tuple[int, int], int],
    transfer_candidates: list[TransferCandidate],
    procurement_recs: list[ProcurementRecommendation],
    config: DomainConfig,
) -> list[DecisionInsight]:
    """Assemble and rank explainable decision insights by risk urgency and expiry impact."""
    transfers_for_rec: dict[tuple[int, int], list[TransferCandidate]] = defaultdict(list)
    for tc in transfer_candidates:
        transfers_for_rec[(tc.to_facility_id, tc.medicine_id)].append(tc)
    proc_by_pair = {(p.facility_id, p.medicine_id): p for p in procurement_recs}

    priority_weights = {
        RiskLevel.CRITICAL: 100.0,
        RiskLevel.HIGH: 70.0,
        RiskLevel.UNKNOWN: 50.0,
        RiskLevel.MEDIUM: 30.0,
        RiskLevel.LOW: 5.0,
    }
    insights: list[DecisionInsight] = []
    for pair in pairs:
        fid, mid = pair
        risk = stockout_risks[pair]
        exp_units = expiry_units_by_pair.get(pair, 0)
        if risk.risk_level == RiskLevel.LOW and exp_units == 0 and pair not in proc_by_pair:
            continue

        actions = _collect_ranked_actions(transfers_for_rec.get(pair, []), proc_by_pair.get(pair))
        evidence = build_stockout_evidence(
            facility=fac_map[fid],
            medicine=med_map[mid],
            forecast=forecasts[pair],
            lead_time=lead_times[pair],
            risk=risk,
            expiry_units_at_risk=exp_units,
            ranked_actions=tuple(actions),
            config=config,
        )
        score = (
            priority_weights[risk.risk_level]
            + (risk.stockout_probability or 0.0) * 20.0
            + min(25.0, exp_units * 0.2)
        )
        insights.append(
            DecisionInsight(
                facility_id=fid,
                medicine_id=mid,
                facility_name=fac_map[fid].name,
                medicine_name=med_map[mid].generic_name,
                risk_level=risk.risk_level,
                priority_score=round(score, 2),
                evidence=evidence,
            )
        )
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
                    rank=rank,
                    action_type=act.action_type,
                    summary=act.summary,
                    risk_before=act.risk_before,
                    risk_after=act.risk_after,
                    stockout_prob_before=act.stockout_prob_before,
                    stockout_prob_after=act.stockout_prob_after,
                    expiry_units_saved=act.expiry_units_saved,
                    wastage_cost_saved=act.wastage_cost_saved,
                )
            )
            rank += 1
    return actions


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
    prevented_pairs = {
        (t.to_facility_id, t.medicine_id)
        for t in realized
        if t.risk_before in (RiskLevel.CRITICAL, RiskLevel.HIGH)
        and t.risk_after in (RiskLevel.MEDIUM, RiskLevel.LOW)
    }

    proposed_persisted = [t for t in persisted_transfers if t.status == "PROPOSED"]
    if proposed_persisted:
        pot_units = sum(t.expiry_units_rescued for t in proposed_persisted)
        pot_cost = round(sum(t.expiry_units_rescued * t.unit_cost for t in proposed_persisted), 2)
        pot_prevented = len(
            {
                (t.to_facility_id, t.medicine_id)
                for t in proposed_persisted
                if t.risk_before in (RiskLevel.CRITICAL, RiskLevel.HIGH)
                and t.risk_after in (RiskLevel.MEDIUM, RiskLevel.LOW)
            }
        )
    else:
        pot_units = sum(tc.expiry_units_rescued for tc in transfer_candidates)
        pot_cost = round(
            sum(
                tc.expiry_units_rescued * med_map[tc.medicine_id].unit_cost
                for tc in transfer_candidates
            ),
            2,
        )
        pot_prevented = len(
            {
                (tc.to_facility_id, tc.medicine_id)
                for tc in transfer_candidates
                if tc.risk_before in (RiskLevel.CRITICAL, RiskLevel.HIGH)
                and tc.risk_after in (RiskLevel.MEDIUM, RiskLevel.LOW)
            }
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
        stockouts_prevented=len(prevented_pairs),
        potential_stockouts_prevented=pot_prevented,
        risk_counts=counts,
    )
