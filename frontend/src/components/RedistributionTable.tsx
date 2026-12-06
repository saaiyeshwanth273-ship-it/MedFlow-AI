import type { TransferProposalItem } from "../api/types";
import { formatProbPct } from "../utils/format";
import { RiskBadge } from "./RiskBadge";

export type TransferDecisionAction = "approve" | "reject" | "complete";

interface RowProps {
  proposal: TransferProposalItem;
  expanded: boolean;
  isOfficer: boolean;
  onToggleEvidence: (id: number) => void;
  onOpenDecision: (proposal: TransferProposalItem, action: TransferDecisionAction) => void;
}

function TransferActionButtons({
  proposal,
  expanded,
  isOfficer,
  onToggleEvidence,
  onOpenDecision,
}: RowProps) {
  return (
    <div className="action-row">
      <button
        type="button"
        className="btn btn-secondary"
        onClick={() => onToggleEvidence(proposal.id)}
      >
        {expanded ? "Hide evidence" : "Evidence"}
      </button>
      {isOfficer && proposal.status === "PROPOSED" && (
        <>
          <button type="button" className="btn" onClick={() => onOpenDecision(proposal, "approve")}>
            Approve
          </button>
          <button
            type="button"
            className="btn btn-danger"
            onClick={() => onOpenDecision(proposal, "reject")}
          >
            Reject
          </button>
        </>
      )}
      {isOfficer && proposal.status === "APPROVED" && (
        <button type="button" className="btn" onClick={() => onOpenDecision(proposal, "complete")}>
          Mark Completed
        </button>
      )}
    </div>
  );
}

function TransferProposalRow(props: RowProps) {
  const { proposal: p } = props;
  return (
    <tr>
      <td>
        #{p.id}
        <div className="kpi-detail">
          {p.proposal_source} ({p.requested_by_username})
        </div>
      </td>
      <td>
        <strong>{p.medicine_name}</strong>
        <div className="kpi-detail">
          {p.from_facility_name} → {p.to_facility_name}
        </div>
      </td>
      <td>
        <span className="mono-text nowrap">{p.batch_code}</span>
        <div>
          <strong>{p.quantity}</strong> {p.unit} ({p.expiry_units_rescued} expiring rescued)
        </div>
      </td>
      <td>
        {p.distance_km.toFixed(1)} km / {p.eta_hours.toFixed(1)}h
        <div className="kpi-detail">{p.remaining_shelf_life_on_arrival_days}d shelf life</div>
      </td>
      <td>
        <RiskBadge level={p.risk_before} /> → <RiskBadge level={p.risk_after} />
        <div className="kpi-detail">
          {formatProbPct(p.stockout_prob_before)} → {formatProbPct(p.stockout_prob_after)}
        </div>
      </td>
      <td>
        <strong className="mono-text">{p.status}</strong>
        <div className="kpi-detail nowrap">Expires {p.expires_on_date}</div>
      </td>
      <td>
        <TransferActionButtons {...props} />
      </td>
    </tr>
  );
}

interface TableProps {
  items: TransferProposalItem[];
  expandedId: number | null;
  canGenerate: boolean;
  isOfficer: boolean;
  onToggleEvidence: (id: number) => void;
  onOpenDecision: (proposal: TransferProposalItem, action: TransferDecisionAction) => void;
}

export function RedistributionTable({
  items,
  expandedId,
  canGenerate,
  isOfficer,
  onToggleEvidence,
  onOpenDecision,
}: TableProps) {
  return (
    <div className="table-scroll">
      <table className="data-table">
        <caption>Inter-facility transfer proposals</caption>
        <thead>
          <tr>
            <th scope="col">ID &amp; Source</th>
            <th scope="col">Route &amp; Medicine</th>
            <th scope="col">Batch &amp; Qty</th>
            <th scope="col">ETA &amp; Shelf Life</th>
            <th scope="col">Risk Reduction</th>
            <th scope="col">Status &amp; TTL</th>
            <th scope="col">Actions</th>
          </tr>
        </thead>
        <tbody>
          {items.length === 0 ? (
            <tr>
              <td colSpan={7}>
                No transfer proposals found.{" "}
                {canGenerate ? "Use 'Generate Optimizer Proposals' to run optimization." : ""}
              </td>
            </tr>
          ) : (
            items.map((p) => (
              <TransferProposalRow
                key={p.id}
                proposal={p}
                expanded={expandedId === p.id}
                isOfficer={isOfficer}
                onToggleEvidence={onToggleEvidence}
                onOpenDecision={onOpenDecision}
              />
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}
