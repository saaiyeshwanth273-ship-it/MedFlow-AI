import { ExpiryFilterBar } from "../components/ExpiryFilterBar";
import { ExpiryTable } from "../components/ExpiryTable";
import { Pagination } from "../components/Pagination";
import { StatusBanner } from "../components/StatusBanner";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { useExpiryRisks } from "../hooks/useExpiryRisks";

export default function ExpiryPage() {
  useDocumentTitle("Medicine Expiry Intelligence");
  const state = useExpiryRisks();

  return (
    <section>
      <h1>Medicine Expiry Intelligence</h1>
      <p className="page-subtitle">
        Batch-level FEFO consumption projection flagging units and cost at risk of expiring unused.
      </p>

      {state.error && <StatusBanner kind="error" message={state.error} />}
      {state.loading && !state.error && (
        <StatusBanner kind="info" message="Loading expiry risk projections..." />
      )}

      <ExpiryFilterBar
        facilities={state.facilities}
        facilityFilter={state.facilityFilter}
        actionFilter={state.actionFilter}
        onlyAtRisk={state.onlyAtRisk}
        onFacilityChange={state.onFacilityChange}
        onActionChange={state.onActionChange}
        onOnlyAtRiskChange={state.onOnlyAtRiskChange}
      />

      <div className="card">
        <ExpiryTable items={state.items} loading={state.loading} />
        <Pagination page={state.page} pageSize={25} total={state.total} onPageChange={state.setPage} />
      </div>
    </section>
  );
}
