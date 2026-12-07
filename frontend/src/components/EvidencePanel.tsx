import type { EvidenceItem } from "../api/types";
import { RiskBadge } from "./RiskBadge";

function EvidenceMeta({ evidence }: { evidence: EvidenceItem }) {
  return (
    <div className="evidence-meta">
      <span>
        <strong>Confidence:</strong> {evidence.confidence}
      </span>
      <span>
        <strong>Usable stock:</strong> {evidence.usable_stock}
      </span>
      <span>
        <strong>Forecast demand:</strong> {evidence.daily_demand_p50.toFixed(2)}/day (
        {evidence.demand_trend_pct >= 0 ? "+" : ""}
        {evidence.demand_trend_pct.toFixed(1)}%)
      </span>
      <span>
        <strong>Lead time:</strong> {evidence.lead_time_mean_days.toFixed(1)} days
      </span>
      <span>
        <strong>Depletion:</strong> {evidence.days_to_stockout_label}
      </span>
    </div>
  );
}

export function EvidencePanel({ evidence }: { evidence: EvidenceItem }) {
  return (
    <section className="evidence-box" aria-label={`Evidence for ${evidence.headline}`}>
      <h3>{evidence.headline}</h3>
      <p>{evidence.narrative}</p>
      <EvidenceMeta evidence={evidence} />

      {evidence.ranked_actions.length > 0 && (
        <div>
          <h4>Ranked Recommended Actions</h4>
          <ol>
            {evidence.ranked_actions.map((act) => (
              <li key={`${act.rank}-${act.action_type}`}>
                <span>{act.summary} </span>
                <RiskBadge level={act.risk_before} /> <span aria-hidden="true">→</span>{" "}
                <RiskBadge level={act.risk_after} />
              </li>
            ))}
          </ol>
        </div>
      )}

      {evidence.data_quality_warnings.length > 0 && (
        <ul className="tag-list" aria-label="Data quality flags">
          {evidence.data_quality_warnings.map((flag) => (
            <li key={flag} className="tag-chip">
              Data flag: {flag}
            </li>
          ))}
        </ul>
      )}

      {evidence.assumptions.length > 0 && (
        <details>
          <summary>Model assumptions ({evidence.assumptions.length})</summary>
          <ul>
            {evidence.assumptions.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
