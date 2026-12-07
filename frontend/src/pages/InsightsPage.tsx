import { InsightsFilterBar, InsightsList } from "../components/InsightsSections";
import { Pagination } from "../components/Pagination";
import { StatusBanner } from "../components/StatusBanner";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { useInsights } from "../hooks/useInsights";

export default function InsightsPage() {
  useDocumentTitle("AI Decision Insights");
  const state = useInsights();

  return (
    <section>
      <h1>AI Decision Intelligence</h1>
      <p className="page-subtitle">
        Every alert and recommendation is explained strictly from computed evidence with simulated
        before/after risk, confidence levels, assumptions, and data-quality warnings.
      </p>

      {state.error && <StatusBanner kind="error" message={state.error} />}
      {state.loading && !state.error && (
        <StatusBanner kind="info" message="Loading decision insights..." />
      )}

      <InsightsFilterBar riskFilter={state.riskFilter} onRiskChange={state.onRiskChange} />
      <InsightsList items={state.items} loading={state.loading} error={state.error} />
      <Pagination page={state.page} pageSize={10} total={state.total} onPageChange={state.setPage} />
    </section>
  );
}
