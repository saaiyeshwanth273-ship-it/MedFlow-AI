import { EvidencePanel } from "../components/EvidencePanel";
import { Pagination } from "../components/Pagination";
import { ProjectionChart } from "../components/ProjectionChart";
import { StatusBanner } from "../components/StatusBanner";
import { StockoutFilterBar } from "../components/StockoutFilterBar";
import { StockoutRiskTable } from "../components/StockoutRiskTable";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { useStockoutRisk } from "../hooks/useStockoutRisk";

export default function StockoutRiskPage() {
  useDocumentTitle("Stockout Risk");
  const state = useStockoutRisk();

  return (
    <section>
      <h1>Predictive Stockout Risk</h1>
      <p className="page-subtitle">
        Adaptive demand forecasting (damped Holt-Winters, Croston-SBA, EWMA) with FEFO usable-only
        depletion and 500-trial seeded Monte Carlo stockout probability.
      </p>

      {state.error && <StatusBanner kind="error" message={state.error} />}
      {state.loading && !state.error && (
        <StatusBanner kind="info" message="Loading stockout risk predictions..." />
      )}

      <StockoutFilterBar
        facilities={state.facilities}
        searchInput={state.searchInput}
        facilityFilter={state.facilityFilter}
        riskFilter={state.riskFilter}
        onSearchChange={state.onSearchChange}
        onFacilityChange={state.onFacilityChange}
        onRiskChange={state.onRiskChange}
      />

      {state.selectedProj && (
        <div>
          <ProjectionChart data={state.selectedProj} />
          <div className="card">
            <EvidencePanel evidence={state.selectedProj.evidence} />
          </div>
        </div>
      )}

      <div className="card">
        <StockoutRiskTable
          items={state.items}
          loading={state.loading}
          sortBy={state.sortBy}
          sortDir={state.sortDir}
          onToggleSort={state.toggleSort}
          onInspect={(row) => void state.loadProjection(row)}
        />
        <Pagination page={state.page} pageSize={20} total={state.total} onPageChange={state.setPage} />
      </div>
    </section>
  );
}
