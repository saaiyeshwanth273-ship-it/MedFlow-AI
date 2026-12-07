import type {
  ProcurementProposalItem,
  ProcurementRecommendationItem,
  UserProfile,
} from "../api/types";
import { formatUsd } from "../utils/format";
import { RiskBadge } from "./RiskBadge";

interface RecTableProps {
  recs: ProcurementRecommendationItem[];
  canCreate: boolean;
  busy: boolean;
  user: UserProfile | null;
  onDraftOrder: (rec: ProcurementRecommendationItem) => void;
}

function RecommendationRow({
  rec: r,
  canCreate,
  busy,
  user,
  onDraftOrder,
}: {
  rec: ProcurementRecommendationItem;
  canCreate: boolean;
  busy: boolean;
  user: UserProfile | null;
  onDraftOrder: (rec: ProcurementRecommendationItem) => void;
}) {
  const locked =
    busy || (user?.role === "facility_manager" && user.facility_id !== r.facility_id);
  return (
    <tr>
      <td>
        <strong>{r.medicine_name}</strong>
        <div className="kpi-detail">{r.facility_name}</div>
      </td>
      <td>
        {r.net_stock_position} / {r.reorder_point.toFixed(1)}
        <div className="kpi-detail">
          Inbound: {r.approved_inbound_transfers} | On-order: {r.on_order_quantity}
        </div>
      </td>
      <td>
        <strong>
          {r.recommended_quantity} {r.unit}
        </strong>
        <div className="kpi-detail">{formatUsd(r.estimated_cost)}</div>
      </td>
      <td className="nowrap">{r.order_by_date}</td>
      <td>
        <RiskBadge level={r.urgency} />
      </td>
      <td>{r.reason}</td>
      {canCreate && (
        <td>
          <button
            type="button"
            className="btn btn-secondary"
            disabled={locked}
            onClick={() => onDraftOrder(r)}
          >
            Draft Proposal
          </button>
        </td>
      )}
    </tr>
  );
}

export function ProcurementRecommendationsTable(props: RecTableProps) {
  return (
    <div className="table-scroll">
      <table className="data-table">
        <caption>Post-redistribution procurement recommendations</caption>
        <thead>
          <tr>
            <th scope="col">Facility &amp; Medicine</th>
            <th scope="col">Net Position / ROP</th>
            <th scope="col">Order Qty &amp; Cost</th>
            <th scope="col">Order By</th>
            <th scope="col">Urgency</th>
            <th scope="col">Reason</th>
            {props.canCreate && <th scope="col">Action</th>}
          </tr>
        </thead>
        <tbody>
          {props.recs.length === 0 ? (
            <tr>
              <td colSpan={props.canCreate ? 7 : 6}>
                No external procurement orders needed after redistribution.
              </td>
            </tr>
          ) : (
            props.recs.map((r) => (
              <RecommendationRow
                key={`${r.facility_id}-${r.medicine_id}`}
                rec={r}
                canCreate={props.canCreate}
                busy={props.busy}
                user={props.user}
                onDraftOrder={props.onDraftOrder}
              />
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}

interface QueueTableProps {
  proposals: ProcurementProposalItem[];
  isOfficer: boolean;
  user: UserProfile | null;
  onOpenDecision: (proposal: ProcurementProposalItem, action: "approve" | "reject") => void;
}

function ProcurementProposalRow({
  proposal: p,
  isOfficer,
  user,
  onOpenDecision,
}: {
  proposal: ProcurementProposalItem;
  isOfficer: boolean;
  user: UserProfile | null;
  onOpenDecision: (proposal: ProcurementProposalItem, action: "approve" | "reject") => void;
}) {
  const selfBlocked = p.proposal_source === "HUMAN" && p.requested_by_user_id === user?.id;
  return (
    <tr>
      <td>
        #{p.id}
        <div className="kpi-detail">
          {p.requested_by_username} ({p.proposal_source})
        </div>
      </td>
      <td>
        <strong>{p.medicine_name}</strong>
        <div className="kpi-detail">{p.facility_name}</div>
      </td>
      <td>
        {p.recommended_quantity} {p.unit} ({formatUsd(p.estimated_cost)})
      </td>
      <td className="nowrap">{p.order_by_date}</td>
      <td className="mono-text">{p.status}</td>
      {isOfficer && (
        <td>
          {p.status === "PROPOSED" ? (
            <div className="action-row">
              <button
                type="button"
                className="btn"
                disabled={selfBlocked}
                onClick={() => onOpenDecision(p, "approve")}
              >
                Approve
              </button>
              <button
                type="button"
                className="btn btn-danger"
                disabled={selfBlocked}
                onClick={() => onOpenDecision(p, "reject")}
              >
                Reject
              </button>
            </div>
          ) : (
            <span>{p.decision_note ?? "—"}</span>
          )}
        </td>
      )}
    </tr>
  );
}

export function ProcurementProposalsTable({
  proposals,
  isOfficer,
  user,
  onOpenDecision,
}: QueueTableProps) {
  return (
    <div className="table-scroll">
      <table className="data-table">
        <caption>Persisted procurement proposals requiring supply officer approval</caption>
        <thead>
          <tr>
            <th scope="col">ID &amp; Requester</th>
            <th scope="col">Facility &amp; Medicine</th>
            <th scope="col">Quantity &amp; Cost</th>
            <th scope="col">Order By</th>
            <th scope="col">Status</th>
            {isOfficer && <th scope="col">Decision</th>}
          </tr>
        </thead>
        <tbody>
          {proposals.length === 0 ? (
            <tr>
              <td colSpan={isOfficer ? 6 : 5}>No persisted procurement proposals yet.</td>
            </tr>
          ) : (
            proposals.map((p) => (
              <ProcurementProposalRow
                key={p.id}
                proposal={p}
                isOfficer={isOfficer}
                user={user}
                onOpenDecision={onOpenDecision}
              />
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}
