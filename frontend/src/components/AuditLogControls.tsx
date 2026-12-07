import { useId } from "react";
import type { AuditLogItem } from "../api/types";

interface AuditFilterBarProps {
  actionFilter: string;
  outcomeFilter: string;
  onActionChange: (val: string) => void;
  onOutcomeChange: (val: string) => void;
}

export function AuditLogFilterBar(props: AuditFilterBarProps) {
  const actionId = useId();
  const outcomeId = useId();

  return (
    <div className="card filter-bar">
      <div className="field-group">
        <label className="field-label" htmlFor={actionId}>
          Action
        </label>
        <select
          id={actionId}
          className="field-select"
          value={props.actionFilter}
          onChange={(e) => props.onActionChange(e.target.value)}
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
          value={props.outcomeFilter}
          onChange={(e) => props.onOutcomeChange(e.target.value)}
        >
          <option value="">All outcomes</option>
          <option value="SUCCESS">SUCCESS</option>
          <option value="DENIED">DENIED</option>
          <option value="FAILURE">FAILURE</option>
        </select>
      </div>
    </div>
  );
}

export function AuditLogTable({ items, loading }: { items: AuditLogItem[]; loading: boolean }) {
  return (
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
  );
}
