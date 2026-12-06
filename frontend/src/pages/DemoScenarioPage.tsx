import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../api/client";
import type { DemoScenarioResponse } from "../api/types";
import { EvidencePanel } from "../components/EvidencePanel";
import { KpiCard } from "../components/KpiCard";
import { RiskBadge } from "../components/RiskBadge";
import { StatusBanner } from "../components/StatusBanner";
import { useAuth } from "../context/AuthContext";
import { useLiveAnnouncer } from "../context/LiveAnnouncerContext";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

export default function DemoScenarioPage() {
  useDocumentTitle("A/B/C Demo Scenario");
  const { user } = useAuth();
  const { announce } = useLiveAnnouncer();

  const [data, setData] = useState<DemoScenarioResponse | null>(null);
  const [banner, setBanner] = useState<{ kind: "error" | "success" | "info"; msg: string } | null>(
    null,
  );
  const [busy, setBusy] = useState(false);

  const loadDemo = useCallback(async () => {
    try {
      const res = await api.getDemoScenario();
      setData(res);
    } catch (err) {
      setBanner({
        kind: "error",
        msg: err instanceof ApiError ? err.message : "Failed to load Demo Scenario.",
      });
    }
  }, []);

  useEffect(() => {
    let active = true;
    api
      .getDemoScenario()
      .then((res) => {
        if (active) setData(res);
      })
      .catch((err: unknown) => {
        if (active) {
          setBanner({
            kind: "error",
            msg: err instanceof ApiError ? err.message : "Failed to load Demo Scenario.",
          });
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const handleGenerate = async () => {
    setBusy(true);
    try {
      const res = await api.generateTransfers("demo");
      const msg = `Generated ${res.created_count} demo transfer proposals (${res.skipped_duplicates} already active).`;
      setBanner({ kind: "success", msg });
      announce(msg);
      await loadDemo();
    } catch (err) {
      setBanner({
        kind: "error",
        msg: err instanceof ApiError ? err.message : "Failed to generate demo proposals.",
      });
    } finally {
      setBusy(false);
    }
  };

  const handleApprove = async (id: number) => {
    setBusy(true);
    try {
      await api.approveTransfer(id, "Approved in Demo Scenario walkthrough");
      const msg = `Approved Demo transfer #${id}.`;
      setBanner({ kind: "success", msg });
      announce(msg);
      await loadDemo();
    } catch (err) {
      setBanner({ kind: "error", msg: err instanceof ApiError ? err.message : "Approval failed." });
    } finally {
      setBusy(false);
    }
  };

  const handleComplete = async (id: number) => {
    setBusy(true);
    try {
      await api.completeTransfer(id, "Simulated delivery completed in Demo walkthrough");
      const msg = `Completed simulated Demo transfer #${id}.`;
      setBanner({ kind: "success", msg });
      announce(msg);
      await loadDemo();
    } catch (err) {
      setBanner({
        kind: "error",
        msg: err instanceof ApiError ? err.message : "Completion failed.",
      });
    } finally {
      setBusy(false);
    }
  };

  const handleReset = async () => {
    setBusy(true);
    try {
      const res = await api.resetDemoScenario();
      setData(res);
      const msg = "Demo scenario reset to canonical A/B/C initial inventory (X: 5/100/20, Y: 80/10/15, Z: 20/15/120).";
      setBanner({ kind: "success", msg });
      announce(msg);
    } catch (err) {
      setBanner({ kind: "error", msg: err instanceof ApiError ? err.message : "Reset failed." });
    } finally {
      setBusy(false);
    }
  };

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
          <button
            type="button"
            className="btn btn-secondary"
            disabled={busy}
            onClick={() => void handleReset()}
          >
            Reset Demo Scenario
          </button>
        )}
      </div>

      <div className="kpi-grid">
        <KpiCard
          label="Demo Medicines at Risk"
          value={data.kpis.medicines_at_risk}
          detail="Pairs in CRITICAL or HIGH stockout risk"
        />
        <KpiCard
          label="Demo Units at Expiry Risk"
          value={data.kpis.units_at_expiry_risk}
          detail={`Estimated value: $${data.kpis.cost_at_expiry_risk.toFixed(2)}`}
        />
        <KpiCard
          label="Wastage Avoided (Approved)"
          value={`${data.kpis.wastage_avoided_units} units`}
          detail={`Potential from proposed: ${data.kpis.potential_wastage_avoided_units} units`}
        />
        <KpiCard
          label="Stockouts Prevented (Approved)"
          value={data.kpis.stockouts_prevented}
          detail={`Potential from proposed: ${data.kpis.potential_stockouts_prevented}`}
        />
      </div>

      <div className="card">
        <h2>Facility Stock &amp; Predicted Stockout Matrix</h2>
        <div className="table-scroll">
          <table className="data-table">
            <caption>Canonical A/B/C x X/Y/Z usable stock and predicted depletion</caption>
            <thead>
              <tr>
                <th scope="col">Facility</th>
                <th scope="col">Medicine</th>
                <th scope="col">Usable Stock</th>
                <th scope="col">Predicted Depletion</th>
                <th scope="col">Risk Level</th>
              </tr>
            </thead>
            <tbody>
              {data.stock_matrix.map((cell) => (
                <tr key={`${cell.facility_code}-${cell.medicine_code}`}>
                  <td>{cell.facility_name}</td>
                  <td>{cell.medicine_name}</td>
                  <td>
                    <strong>{cell.usable_stock}</strong>
                  </td>
                  <td>{cell.days_to_stockout_label}</td>
                  <td>
                    <RiskBadge level={cell.risk_level} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card">
        <h2>Demo Transfer Proposals &amp; Explanations</h2>
        {data.proposals.length === 0 ? (
          <p>
            No persisted demo proposals yet. Click{" "}
            <strong>Run Redistribution Optimizer (Demo)</strong> to generate the B → A Medicine X
            transfer proposal.
          </p>
        ) : (
          data.proposals.map((p) => (
            <div className="card" key={p.id}>
              <div className="action-row">
                <strong>
                  #{p.id}: {p.from_facility_name} → {p.to_facility_name} ({p.quantity} {p.unit}{" "}
                  {p.medicine_name})
                </strong>
                <span className="mono-text">Status: {p.status}</span>
                {isOfficer && p.status === "PROPOSED" && (
                  <button
                    type="button"
                    className="btn"
                    disabled={busy}
                    onClick={() => void handleApprove(p.id)}
                  >
                    Approve Transfer
                  </button>
                )}
                {isOfficer && p.status === "APPROVED" && (
                  <button
                    type="button"
                    className="btn"
                    disabled={busy}
                    onClick={() => void handleComplete(p.id)}
                  >
                    Simulate Completion
                  </button>
                )}
              </div>
              <EvidencePanel evidence={p.evidence} />
            </div>
          ))
        )}
      </div>
    </section>
  );
}
