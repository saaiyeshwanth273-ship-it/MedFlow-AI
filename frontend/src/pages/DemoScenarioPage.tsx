import {
  DemoKpiGrid,
  DemoProposalsList,
  DemoStockMatrix,
} from "../components/DemoScenarioSections";
import { StatusBanner } from "../components/StatusBanner";
import { useAuth } from "../context/AuthContext";
import { useDemoScenario } from "../hooks/useDemoScenario";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

export default function DemoScenarioPage() {
  useDocumentTitle("A/B/C Demo Scenario");
  const { user } = useAuth();
  const { data, banner, busy, handleGenerate, handleApprove, handleComplete, handleReset } =
    useDemoScenario();

  if (!data) {
    return (
      <section>
        <h1>Canonical Demo Scenario (Facilities A / B / C)</h1>
        {banner ? (
          <StatusBanner kind={banner.kind} message={banner.msg} />
        ) : (
          <StatusBanner kind="info" message="Loading A/B/C Demo Scenario..." />
        )}
      </section>
    );
  }

  const isOfficer = user?.role === "supply_officer";
  const canGenerate = isOfficer || user?.role === "facility_manager";

  return (
    <section>
      <h1>Canonical Demo Scenario (Facilities A / B / C)</h1>
      <p className="page-subtitle">
        Reproduces the exact problem statement: Medicine X (5 / 100 / 20), Medicine Y (80 / 10 /
        15), Medicine Z (20 / 15 / 120) at simulation date <strong>{data.as_of_date}</strong>.
      </p>

      {banner && <StatusBanner kind={banner.kind} message={banner.msg} />}

      <div className="action-row card">
        {canGenerate && (
          <button type="button" className="btn" disabled={busy} onClick={() => void handleGenerate()}>
            Run Redistribution Optimizer (Demo)
          </button>
        )}
        {isOfficer && (
          <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => void handleReset()}>
            Reset Demo Scenario
          </button>
        )}
      </div>

      <DemoKpiGrid kpis={data.kpis} />
      <DemoStockMatrix cells={data.stock_matrix} />
      <DemoProposalsList
        proposals={data.proposals}
        isOfficer={isOfficer}
        busy={busy}
        onApprove={(id) => void handleApprove(id)}
        onComplete={(id) => void handleComplete(id)}
      />
    </section>
  );
}
