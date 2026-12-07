import { useId } from "react";
import type { InsightItem } from "../api/types";
import { EvidencePanel } from "./EvidencePanel";
import { RiskBadge } from "./RiskBadge";

export function InsightsFilterBar({
  riskFilter,
  onRiskChange,
}: {
  riskFilter: string;
  onRiskChange: (val: string) => void;
}) {
  const riskId = useId();

  return (
    <div className="card filter-bar">
      <div className="field-group">
        <label className="field-label" htmlFor={riskId}>
          Filter by risk tier
        </label>
        <select
          id={riskId}
          className="field-select"
          value={riskFilter}
          onChange={(e) => onRiskChange(e.target.value)}
        >
          <option value="">All priority insights</option>
          <option value="CRITICAL">Critical</option>
          <option value="HIGH">High</option>
          <option value="UNKNOWN">Unknown history</option>
          <option value="MEDIUM">Medium</option>
        </select>
      </div>
    </div>
  );
}

export function InsightsList({
  items,
  loading,
  error,
}: {
  items: InsightItem[];
  loading: boolean;
  error: string | null;
}) {
  if (!loading && !error && items.length === 0) {
    return (
      <div className="card">
        <p>No decision insights match the selected risk tier.</p>
      </div>
    );
  }

  return (
    <>
      {items.map((ins) => (
        <article className="card" key={`${ins.facility_id}-${ins.medicine_id}`}>
          <div className="action-row">
            <RiskBadge level={ins.risk_level} />
            <h2>
              {ins.medicine_name} — {ins.facility_name}
            </h2>
            <span className="kpi-detail">Priority score: {ins.priority_score.toFixed(1)}</span>
          </div>
          <EvidencePanel evidence={ins.evidence} />
        </article>
      ))}
    </>
  );
}
