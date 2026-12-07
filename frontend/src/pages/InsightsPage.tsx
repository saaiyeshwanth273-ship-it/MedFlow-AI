import { useEffect, useId, useState } from "react";
import { api, ApiError } from "../api/client";
import type { InsightItem } from "../api/types";
import { EvidencePanel } from "../components/EvidencePanel";
import { Pagination } from "../components/Pagination";
import { RiskBadge } from "../components/RiskBadge";
import { StatusBanner } from "../components/StatusBanner";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

export default function InsightsPage() {
  useDocumentTitle("AI Decision Insights");
  const riskId = useId();
  const [riskFilter, setRiskFilter] = useState("");
  const [page, setPage] = useState(1);
  const [items, setItems] = useState<InsightItem[]>([]);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const requestKey = `${riskFilter}|${page}`;
  const loading = loadedKey !== requestKey;

  useEffect(() => {
    let active = true;
    api
      .getInsights({
        scenario: "main",
        risk_level: riskFilter || undefined,
        page,
        page_size: 10,
      })
      .then((res) => {
        if (!active) return;
        setItems(res.items);
        setTotal(res.total);
        setError(null);
        setLoadedKey(requestKey);
      })
      .catch((err: unknown) => {
        if (active) {
          setError(err instanceof ApiError ? err.message : "Failed to load insights.");
          setLoadedKey(requestKey);
        }
      });
    return () => {
      active = false;
    };
  }, [riskFilter, page, requestKey]);

  return (
    <section>
      <h1>AI Decision Intelligence</h1>
      <p className="page-subtitle">
        Every alert and recommendation is explained strictly from computed evidence with simulated
        before/after risk, confidence levels, assumptions, and data-quality warnings.
      </p>

      {error && <StatusBanner kind="error" message={error} />}
      {loading && !error && <StatusBanner kind="info" message="Loading decision insights..." />}

      <div className="card filter-bar">
        <div className="field-group">
          <label className="field-label" htmlFor={riskId}>
            Filter by risk tier
          </label>
          <select
            id={riskId}
            className="field-select"
            value={riskFilter}
            onChange={(e) => {
              setRiskFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All priority insights</option>
            <option value="CRITICAL">Critical</option>
            <option value="HIGH">High</option>
            <option value="UNKNOWN">Unknown history</option>
            <option value="MEDIUM">Medium</option>
          </select>
        </div>
      </div>

      {!loading && !error && items.length === 0 ? (
        <div className="card">
          <p>No decision insights match the selected risk tier.</p>
        </div>
      ) : (
        items.map((ins) => (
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
        ))
      )}

      <Pagination page={page} pageSize={10} total={total} onPageChange={setPage} />
    </section>
  );
}
