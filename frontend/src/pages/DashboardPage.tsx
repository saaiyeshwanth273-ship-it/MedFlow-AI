import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { DashboardResponse } from "../api/types";
import { EvidencePanel } from "../components/EvidencePanel";
import { KpiCard } from "../components/KpiCard";
import { RiskBadge } from "../components/RiskBadge";
import { StatusBanner } from "../components/StatusBanner";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { formatProbPct } from "../utils/format";

export default function DashboardPage() {
  useDocumentTitle("Dashboard");
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api
      .getDashboard("main")
      .then((res) => {
        if (active) setData(res);
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof ApiError ? err.message : "Failed to load dashboard.");
      });
    return () => {
      active = false;
    };
  }, []);

  if (error) {
    return (
      <section>
        <h1>Supply Intelligence Dashboard</h1>
        <StatusBanner kind="error" message={error} />
      </section>
    );
  }

  if (!data) {
    return (
      <section>
        <h1>Supply Intelligence Dashboard</h1>
        <StatusBanner kind="info" message="Loading network supply intelligence..." />
      </section>
    );
  }

  const fmtUsd = (val: number) =>
    `$${val.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  const { kpis } = data;
  return (
    <section>
      <h1>Supply Intelligence Dashboard</h1>
      <p className="page-subtitle">
        Regional simulated network snapshot anchored at simulation date{" "}
        <strong>{data.as_of_date}</strong>.
      </p>

      <div className="kpi-grid" aria-label="Key supply intelligence indicators">
        <KpiCard
          label="Medicines at Stockout Risk"
          value={kpis.medicines_at_risk}
          detail={`${kpis.risk_counts.CRITICAL ?? 0} Critical, ${kpis.risk_counts.HIGH ?? 0} High, ${kpis.unknown_risk_items} Unknown history`}
        />
        <KpiCard
          label="Units at Expiry Risk"
          value={kpis.units_at_expiry_risk.toLocaleString()}
          detail={`Estimated value at risk: ${fmtUsd(kpis.cost_at_expiry_risk)}`}
        />
        <KpiCard
          label="Wastage Avoided (Approved)"
          value={`${kpis.wastage_avoided_units.toLocaleString()} units`}
          detail={`${fmtUsd(kpis.wastage_avoided_cost)} approved | Potential from proposed: ${kpis.potential_wastage_avoided_units.toLocaleString()} units (${fmtUsd(kpis.potential_wastage_avoided_cost)})`}
        />
        <KpiCard
          label="Stockouts Prevented (Approved)"
          value={kpis.stockouts_prevented}
          detail={`Potential stockouts prevented by active proposals: ${kpis.potential_stockouts_prevented}`}
        />
      </div>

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
              {data.top_risks.length === 0 ? (
                <tr>
                  <td colSpan={6}>No urgent stockout risks identified at this simulation date.</td>
                </tr>
              ) : (
                data.top_risks.map((row) => (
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

      <div className="card">
        <h2>Top Explainable Decision Insights</h2>
        {data.top_insights.length === 0 ? (
          <p className="kpi-detail">No priority decision insights generated for this snapshot.</p>
        ) : (
          data.top_insights.map((ins) => (
            <EvidencePanel key={`${ins.facility_id}-${ins.medicine_id}`} evidence={ins.evidence} />
          ))
        )}
      </div>
    </section>
  );
}
