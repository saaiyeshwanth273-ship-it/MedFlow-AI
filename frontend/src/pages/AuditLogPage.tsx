import { useEffect, useId, useState } from "react";
import { api, ApiError } from "../api/client";
import type { AuditLogItem } from "../api/types";
import { Pagination } from "../components/Pagination";
import { StatusBanner } from "../components/StatusBanner";
import { useAuth } from "../context/AuthContext";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

export default function AuditLogPage() {
  useDocumentTitle("Audit Log");
  const { user } = useAuth();
  const actionId = useId();
  const outcomeId = useId();

  const [actionFilter, setActionFilter] = useState("");
  const [outcomeFilter, setOutcomeFilter] = useState("");
  const [page, setPage] = useState(1);
  const [items, setItems] = useState<AuditLogItem[]>([]);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const requestKey = `${actionFilter}|${outcomeFilter}|${page}`;
  const loading = user?.role === "supply_officer" && loadedKey !== requestKey;

  useEffect(() => {
    if (user?.role !== "supply_officer") return;
    let active = true;
    api
      .getAuditLogs({
        action: actionFilter || undefined,
        outcome: outcomeFilter || undefined,
        page,
        page_size: 25,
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
          setError(err instanceof ApiError ? err.message : "Failed to load audit log.");
          setLoadedKey(requestKey);
        }
      });
    return () => {
      active = false;
    };
  }, [user?.role, actionFilter, outcomeFilter, page, requestKey]);

  if (user?.role !== "supply_officer") {
    return (
      <section>
        <h1>Security &amp; Governance Audit Log</h1>
        <StatusBanner
          kind="error"
          message="Access denied: only Supply Officers may inspect the append-only audit log."
        />
      </section>
    );
  }

  return (
    <section>
      <h1>Security &amp; Governance Audit Log</h1>
      <p className="page-subtitle">
        Append-only database-protected trail of authentication, proposal decisions, and denied
        authorization attempts (zero patient PII or credentials stored).
      </p>

      {error && <StatusBanner kind="error" message={error} />}
      {loading && !error && <StatusBanner kind="info" message="Loading audit log entries..." />}

      <div className="card filter-bar">
        <div className="field-group">
          <label className="field-label" htmlFor={actionId}>
            Action
          </label>
          <select
            id={actionId}
            className="field-select"
            value={actionFilter}
            onChange={(e) => {
              setActionFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All actions</option>
            <option value="LOGIN">LOGIN</option>
            <option value="LOGOUT">LOGOUT</option>
            <option value="TRANSFER_GENERATE">TRANSFER_GENERATE</option>
            <option value="TRANSFER_APPROVED">TRANSFER_APPROVED</option>
            <option value="TRANSFER_REJECTED">TRANSFER_REJECTED</option>
            <option value="TRANSFER_COMPLETED">TRANSFER_COMPLETED</option>
            <option value="PROCUREMENT_APPROVED">PROCUREMENT_APPROVED</option>
            <option value="ROLE_DENIED">ROLE_DENIED</option>
            <option value="BOLA_DENIED">BOLA_DENIED</option>
            <option value="SELF_APPROVAL_DENIED">SELF_APPROVAL_DENIED</option>
          </select>
        </div>

        <div className="field-group">
          <label className="field-label" htmlFor={outcomeId}>
            Outcome
          </label>
          <select
            id={outcomeId}
            className="field-select"
            value={outcomeFilter}
            onChange={(e) => {
              setOutcomeFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All outcomes</option>
            <option value="SUCCESS">SUCCESS</option>
            <option value="DENIED">DENIED</option>
            <option value="FAILURE">FAILURE</option>
          </select>
        </div>
      </div>

      <div className="card">
        <div className="table-scroll">
          <table className="data-table">
            <caption>Append-only audit trail entries</caption>
            <thead>
              <tr>
                <th scope="col">Timestamp (UTC)</th>
                <th scope="col">Actor &amp; Role</th>
                <th scope="col">Action</th>
                <th scope="col">Resource</th>
                <th scope="col">Outcome</th>
                <th scope="col">Correlation ID</th>
              </tr>
            </thead>
            <tbody>
              {!loading && items.length === 0 ? (
                <tr>
                  <td colSpan={6}>No audit log entries match the current filters.</td>
                </tr>
              ) : (
                items.map((entry) => (
                  <tr key={entry.id}>
                    <td className="mono-text">{entry.timestamp_utc}</td>
                    <td>
                      {entry.actor_username} ({entry.actor_role})
                    </td>
                    <td className="mono-text">{entry.action}</td>
                    <td className="mono-text">
                      {entry.resource_type}:{entry.resource_id}
                    </td>
                    <td className="mono-text">{entry.outcome}</td>
                    <td className="mono-text">{entry.correlation_id}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        <Pagination page={page} pageSize={25} total={total} onPageChange={setPage} />
      </div>
    </section>
  );
}
