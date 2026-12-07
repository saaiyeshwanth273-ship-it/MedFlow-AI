import {
  DashboardInsightsCard,
  DashboardKpiGrid,
  DashboardTopRisks,
} from "../components/DashboardSections";
import { StatusBanner } from "../components/StatusBanner";
import { useDashboard } from "../hooks/useDashboard";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

export default function DashboardPage() {
  useDocumentTitle("Dashboard");
  const { data, error } = useDashboard();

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

  return (
    <section>
      <h1>Supply Intelligence Dashboard</h1>
      <p className="page-subtitle">
        Regional simulated network snapshot anchored at simulation date{" "}
        <strong>{data.as_of_date}</strong>.
      </p>

      <DashboardKpiGrid kpis={data.kpis} />
      <DashboardTopRisks topRisks={data.top_risks} />
      <DashboardInsightsCard insights={data.top_insights} />
    </section>
  );
}
