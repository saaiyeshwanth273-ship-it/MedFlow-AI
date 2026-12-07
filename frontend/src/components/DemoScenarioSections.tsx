import type {
  DemoScenarioResponse,
  DemoStockCell,
  TransferProposalItem,
} from "../api/types";
import { EvidencePanel } from "./EvidencePanel";
import { KpiCard } from "./KpiCard";
import { RiskBadge } from "./RiskBadge";

export function DemoKpiGrid({ kpis }: { kpis: DemoScenarioResponse["kpis"] }) {
  return (
    <div className="kpi-grid">
      <KpiCard
        label="Demo Medicines at Risk"
        value={kpis.medicines_at_risk}
        detail="Pairs in CRITICAL or HIGH stockout risk"
      />
      <KpiCard
        label="Demo Units at Expiry Risk"
        value={kpis.units_at_expiry_risk}
        detail={`Estimated value: $${kpis.cost_at_expiry_risk.toFixed(2)}`}
      />
      <KpiCard
        label="Wastage Avoided (Approved)"
        value={`${kpis.wastage_avoided_units} units`}
        detail={`Potential from proposed: ${kpis.potential_wastage_avoided_units} units`}
      />
      <KpiCard
        label="Stockouts Prevented (Approved)"
        value={kpis.stockouts_prevented}
        detail={`Potential from proposed: ${kpis.potential_stockouts_prevented}`}
      />
    </div>
  );
}

export function DemoStockMatrix({ cells }: { cells: DemoStockCell[] }) {
  return (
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
            {cells.map((cell) => (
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
  );
}

interface DemoProposalsProps {
  proposals: TransferProposalItem[];
  isOfficer: boolean;
  busy: boolean;
  onApprove: (id: number) => void;
  onComplete: (id: number) => void;
}

function DemoProposalCard({
  proposal: p,
  isOfficer,
  busy,
  onApprove,
  onComplete,
}: {
  proposal: TransferProposalItem;
  isOfficer: boolean;
  busy: boolean;
  onApprove: (id: number) => void;
  onComplete: (id: number) => void;
}) {
  return (
    <div className="card">
      <div className="action-row">
        <strong>
          #{p.id}: {p.from_facility_name} → {p.to_facility_name} ({p.quantity} {p.unit}{" "}
          {p.medicine_name})
        </strong>
        <span className="mono-text">Status: {p.status}</span>
        {isOfficer && p.status === "PROPOSED" && (
          <button type="button" className="btn" disabled={busy} onClick={() => onApprove(p.id)}>
            Approve Transfer
          </button>
        )}
        {isOfficer && p.status === "APPROVED" && (
          <button type="button" className="btn" disabled={busy} onClick={() => onComplete(p.id)}>
            Simulate Completion
          </button>
        )}
      </div>
      <EvidencePanel evidence={p.evidence} />
    </div>
  );
}

export function DemoProposalsList(props: DemoProposalsProps) {
  return (
    <div className="card">
      <h2>Demo Transfer Proposals &amp; Explanations</h2>
      {props.proposals.length === 0 ? (
        <p>
          No persisted demo proposals yet. Click{" "}
          <strong>Run Redistribution Optimizer (Demo)</strong> to generate the B → A Medicine X
          transfer proposal.
        </p>
      ) : (
        props.proposals.map((p) => (
          <DemoProposalCard
            key={p.id}
            proposal={p}
            isOfficer={props.isOfficer}
            busy={props.busy}
            onApprove={props.onApprove}
            onComplete={props.onComplete}
          />
        ))
      )}
    </div>
  );
}
