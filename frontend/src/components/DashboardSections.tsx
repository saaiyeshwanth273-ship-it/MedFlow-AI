import { Link } from "react-router-dom";
import type { DashboardResponse, InsightItem, StockoutRiskItem } from "../api/types";
import { formatProbPct, formatUsd } from "../utils/format";
import { EvidencePanel } from "./EvidencePanel";
import { KpiCard } from "./KpiCard";
import { RiskBadge } from "./RiskBadge";

export function DashboardKpiGrid({ kpis }: { kpis: DashboardResponse["kpis"] }) {
  return (
    <div className="kpi-grid" aria-label="Key supply intelligence indicators">
      <KpiCard
        label="Medicines at Stockout Risk"
        value={kpis.medicines_at_risk}
        detail={`${kpis.risk_counts.CRITICAL ?? 0} Critical, ${kpis.risk_counts.HIGH ?? 0} High, ${kpis.unknown_risk_items} Unknown history`}
      />
      <KpiCard
        label="Units at Expiry Risk"
        value={kpis.units_at_expiry_risk.toLocaleString()}
        detail={`Estimated value at risk: ${formatUsd(kpis.cost_at_expiry_risk)}`}
      />
      <KpiCard
        label="Wastage Avoided (Approved)"
        value={`${kpis.wastage_avoided_units.toLocaleString()} units`}
        detail={`${formatUsd(kpis.wastage_avoided_cost)} approved | Potential from proposed: ${kpis.potential_wastage_avoided_units.toLocaleString()} units (${formatUsd(kpis.potential_wastage_avoided_cost)})`}
      />
      <KpiCard
        label="Stockouts Prevented (Approved)"
        value={kpis.stockouts_prevented}
        detail={`Potential stockouts prevented by active proposals: ${kpis.potential_stockouts_prevented}`}
      />
    </div>
  );
}

export function DashboardTopRisks({ topRisks }: { topRisks: StockoutRiskItem[] }) {
  return (
    <div className="card">
      <h2>Most Urgent Stockout Risks</h2>
      <div className="table-scroll">
        <table className="data-table">
          <caption>Top 10 facility-medicine pairs ranked by urgency</caption>
          <thead>
            <tr>
              <th scope="col">Facility</th>
              <th scope="col">Medicine</th>
              <th scope="col">Usable Stock</th>
              <th scope="col">Projected Depletion</th>
              <th scope="col">Stockout Prob.</th>
              <th scope="col">Risk</th>
            </tr>
          </thead>
          <tbody>
            {topRisks.length === 0 ? (
              <tr>
                <td colSpan={6}>No urgent stockout risks identified at this simulation date.</td>
              </tr>
            ) : (
              topRisks.map((row) => (
                <tr key={`${row.facility_id}-${row.medicine_id}`}>
                  <td>{row.facility_name}</td>
                  <td>{row.medicine_name}</td>
                  <td>
                    {row.usable_stock} {row.unit}
                  </td>
                  <td>{row.days_to_stockout_label}</td>
                  <td>{formatProbPct(row.stockout_probability)}</td>
                  <td>
                    <RiskBadge level={row.risk_level} />
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
      <div className="action-row">
        <Link to="/stockout" className="btn btn-secondary">
          Explore all stockout risks
        </Link>
        <Link to="/redistribution" className="btn">
          Review redistribution proposals
        </Link>
        <Link to="/demo" className="btn btn-secondary">
          Run A/B/C Demo Scenario
        </Link>
      </div>
    </div>
  );
}

export function DashboardInsightsCard({ insights }: { insights: InsightItem[] }) {
  return (
    <div className="card">
      <h2>Top Explainable Decision Insights</h2>
      {insights.length === 0 ? (
        <p className="kpi-detail">No priority decision insights generated for this snapshot.</p>
      ) : (
        insights.map((ins) => (
          <EvidencePanel key={`${ins.facility_id}-${ins.medicine_id}`} evidence={ins.evidence} />
        ))
      )}
    </div>
  );
}
