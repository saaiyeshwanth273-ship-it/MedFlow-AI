import { AuditLogFilterBar, AuditLogTable } from "../components/AuditLogControls";
import { Pagination } from "../components/Pagination";
import { StatusBanner } from "../components/StatusBanner";
import { useAuth } from "../context/AuthContext";
import { useAuditLogs } from "../hooks/useAuditLogs";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

export default function AuditLogPage() {
  useDocumentTitle("Audit Log");
  const { user } = useAuth();
  const isOfficer = user?.role === "supply_officer";
  const state = useAuditLogs(isOfficer);

  if (!isOfficer) {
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

      {state.error && <StatusBanner kind="error" message={state.error} />}
      {state.loading && !state.error && (
        <StatusBanner kind="info" message="Loading audit log entries..." />
      )}

      <AuditLogFilterBar
        actionFilter={state.actionFilter}
        outcomeFilter={state.outcomeFilter}
        onActionChange={state.onActionChange}
        onOutcomeChange={state.onOutcomeChange}
      />

      <div className="card">
        <AuditLogTable items={state.items} loading={state.loading} />
        <Pagination page={state.page} pageSize={25} total={state.total} onPageChange={state.setPage} />
      </div>
    </section>
  );
}
