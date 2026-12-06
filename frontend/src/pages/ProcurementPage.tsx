import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../api/client";
import type {
  ProcurementProposalItem,
  ProcurementRecommendationItem,
} from "../api/types";
import { DecisionDialog } from "../components/DecisionDialog";
import { Pagination } from "../components/Pagination";
import { RiskBadge } from "../components/RiskBadge";
import { StatusBanner } from "../components/StatusBanner";
import { useAuth } from "../context/AuthContext";
import { useLiveAnnouncer } from "../context/LiveAnnouncerContext";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

export default function ProcurementPage() {
  useDocumentTitle("Procurement Planning");
  const { user } = useAuth();
  const { announce } = useLiveAnnouncer();

  const [recs, setRecs] = useState<ProcurementRecommendationItem[]>([]);
  const [recTotal, setRecTotal] = useState(0);
  const [recPage, setRecPage] = useState(1);
  const [proposals, setProposals] = useState<ProcurementProposalItem[]>([]);
  const [banner, setBanner] = useState<{ kind: "error" | "success" | "info"; msg: string } | null>(
    null,
  );
  const [dialogTarget, setDialogTarget] = useState<{
    proposal: ProcurementProposalItem;
    action: "approve" | "reject";
  } | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const loadAll = useCallback(async () => {
    try {
      const [recRes, propRes] = await Promise.all([
        api.getProcurementRecommendations({ scenario: "main", page: recPage, page_size: 20 }),
        api.getProcurementProposals({ scenario: "main", page: 1, page_size: 25 }),
      ]);
      setRecs(recRes.items);
      setRecTotal(recRes.total);
      setProposals(propRes.items);
    } catch (err) {
      setBanner({
        kind: "error",
        msg: err instanceof ApiError ? err.message : "Failed to load procurement plan.",
      });
    }
  }, [recPage]);

  useEffect(() => {
    let active = true;
    Promise.all([
      api.getProcurementRecommendations({ scenario: "main", page: recPage, page_size: 20 }),
      api.getProcurementProposals({ scenario: "main", page: 1, page_size: 25 }),
    ])
      .then(([recRes, propRes]) => {
        if (!active) return;
        setRecs(recRes.items);
        setRecTotal(recRes.total);
        setProposals(propRes.items);
      })
      .catch((err: unknown) => {
        if (active) {
          setBanner({
            kind: "error",
            msg: err instanceof ApiError ? err.message : "Failed to load procurement plan.",
          });
        }
      });
    return () => {
      active = false;
    };
  }, [recPage]);

  const handleRequestOrder = async (rec: ProcurementRecommendationItem) => {
    setBusy(true);
    try {
      const created = await api.createProcurementProposal({
        scenario: "main",
        facility_id: rec.facility_id,
        medicine_id: rec.medicine_id,
      });
      const msg = `Created procurement proposal #${created.id} for ${rec.medicine_name}.`;
      setBanner({ kind: "success", msg });
      announce(msg);
      await loadAll();
    } catch (err) {
      setBanner({
        kind: "error",
        msg: err instanceof ApiError ? err.message : "Failed to create procurement proposal.",
      });
    } finally {
      setBusy(false);
    }
  };

  const handleDecision = async () => {
    if (!dialogTarget) return;
    if (dialogTarget.action === "reject" && note.trim().length < 3) {
      setBanner({ kind: "error", msg: "Provide a rejection reason of at least 3 characters." });
      return;
    }
    setBusy(true);
    try {
      if (dialogTarget.action === "approve") {
        await api.approveProcurement(dialogTarget.proposal.id, note.trim());
      } else {
        await api.rejectProcurement(dialogTarget.proposal.id, note.trim());
      }
      const msg = `Procurement proposal #${dialogTarget.proposal.id} ${dialogTarget.action}d.`;
      setBanner({ kind: "success", msg });
      announce(msg);
      setDialogTarget(null);
      setNote("");
      await loadAll();
    } catch (err) {
      setBanner({
        kind: "error",
        msg: err instanceof ApiError ? err.message : "Decision failed.",
      });
    } finally {
      setBusy(false);
    }
  };

  const canCreate = user?.role === "supply_officer" || user?.role === "facility_manager";
  const isOfficer = user?.role === "supply_officer";

  return (
    <section>
      <h1>Intelligent Procurement Planning</h1>
      <p className="page-subtitle">
        Computed strictly AFTER redistribution so approved inbound transfers reduce external
        purchasing. Respects unified safety stock, MOQ, pack size, shelf life, and storage limits.
      </p>

      {banner && <StatusBanner kind={banner.kind} message={banner.msg} />}

      <div className="card">
        <h2>Recommended External Orders</h2>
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
                {canCreate && <th scope="col">Action</th>}
              </tr>
            </thead>
            <tbody>
              {recs.map((r) => (
                <tr key={`${r.facility_id}-${r.medicine_id}`}>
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
                    <div className="kpi-detail">${r.estimated_cost.toFixed(2)}</div>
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
                        disabled={
                          busy ||
                          (user?.role === "facility_manager" &&
                            user.facility_id !== r.facility_id)
                        }
                        onClick={() => void handleRequestOrder(r)}
                      >
                        Draft Proposal
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <Pagination page={recPage} pageSize={20} total={recTotal} onPageChange={setRecPage} />
      </div>

      <div className="card">
        <h2>Procurement Proposal Queue</h2>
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
                  <tr key={p.id}>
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
                      {p.recommended_quantity} {p.unit} (${p.estimated_cost.toFixed(2)})
                    </td>
                    <td>{p.order_by_date}</td>
                    <td className="mono-text">{p.status}</td>
                    {isOfficer && (
                      <td>
                        {p.status === "PROPOSED" ? (
                          <div className="action-row">
                            <button
                              type="button"
                              className="btn"
                              disabled={
                                p.proposal_source === "HUMAN" && p.requested_by_user_id === user?.id
                              }
                              onClick={() => {
                                setNote("");
                                setDialogTarget({ proposal: p, action: "approve" });
                              }}
                            >
                              Approve
                            </button>
                            <button
                              type="button"
                              className="btn btn-danger"
                              disabled={
                                p.proposal_source === "HUMAN" && p.requested_by_user_id === user?.id
                              }
                              onClick={() => {
                                setNote("");
                                setDialogTarget({ proposal: p, action: "reject" });
                              }}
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
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <DecisionDialog
        open={dialogTarget !== null}
        title={
          dialogTarget
            ? `Confirm ${dialogTarget.action} for Procurement #${dialogTarget.proposal.id}`
            : ""
        }
        summary={
          dialogTarget
            ? `Order ${dialogTarget.proposal.recommended_quantity} ${dialogTarget.proposal.unit} ` +
              `of ${dialogTarget.proposal.medicine_name} for ${dialogTarget.proposal.facility_name}.`
            : ""
        }
        actionLabel={dialogTarget?.action ?? ""}
        requireReason={dialogTarget?.action === "reject"}
        note={note}
        busy={busy}
        onNoteChange={setNote}
        onConfirm={() => void handleDecision()}
        onClose={() => setDialogTarget(null)}
      />
    </section>
  );
}
