import { useCallback, useEffect, useId, useState } from "react";
import { api, ApiError } from "../api/client";
import type { TransferProposalItem } from "../api/types";
import { DecisionDialog } from "../components/DecisionDialog";
import { EvidencePanel } from "../components/EvidencePanel";
import { Pagination } from "../components/Pagination";
import { RiskBadge } from "../components/RiskBadge";
import { StatusBanner } from "../components/StatusBanner";
import { useAuth } from "../context/AuthContext";
import { useLiveAnnouncer } from "../context/LiveAnnouncerContext";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

type DecisionAction = "approve" | "reject" | "complete";

export default function RedistributionPage() {
  useDocumentTitle("Stock Redistribution");
  const { user } = useAuth();
  const { announce } = useLiveAnnouncer();
  const statusId = useId();

  const [items, setItems] = useState<TransferProposalItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState("");
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [banner, setBanner] = useState<{ kind: "error" | "success" | "info"; msg: string } | null>(
    null,
  );
  const [dialogTarget, setDialogTarget] = useState<{
    proposal: TransferProposalItem;
    action: DecisionAction;
  } | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const loadProposals = useCallback(async () => {
    try {
      const res = await api.getTransferProposals({
        scenario: "main",
        status: statusFilter || undefined,
        page,
        page_size: 20,
      });
      setItems(res.items);
      setTotal(res.total);
    } catch (err) {
      setBanner({
        kind: "error",
        msg: err instanceof ApiError ? err.message : "Failed to load transfer proposals.",
      });
    }
  }, [statusFilter, page]);

  useEffect(() => {
    let active = true;
    api
      .getTransferProposals({
        scenario: "main",
        status: statusFilter || undefined,
        page,
        page_size: 20,
      })
      .then((res) => {
        if (!active) return;
        setItems(res.items);
        setTotal(res.total);
      })
      .catch((err: unknown) => {
        if (active) {
          setBanner({
            kind: "error",
            msg: err instanceof ApiError ? err.message : "Failed to load transfer proposals.",
          });
        }
      });
    return () => {
      active = false;
    };
  }, [statusFilter, page]);

  const handleGenerate = async () => {
    setBusy(true);
    try {
      const res = await api.generateTransfers("main");
      const msg = `Generated ${res.created_count} new proposals (${res.skipped_duplicates} active duplicates skipped).`;
      setBanner({ kind: "success", msg });
      announce(msg);
      await loadProposals();
    } catch (err) {
      setBanner({
        kind: "error",
        msg: err instanceof ApiError ? err.message : "Failed to generate proposals.",
      });
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmDecision = async () => {
    if (!dialogTarget) return;
    if (dialogTarget.action === "reject" && note.trim().length < 3) {
      setBanner({ kind: "error", msg: "Provide a rejection reason of at least 3 characters." });
      return;
    }
    setBusy(true);
    try {
      const { proposal, action } = dialogTarget;
      if (action === "approve") {
        await api.approveTransfer(proposal.id, note.trim());
      } else if (action === "reject") {
        await api.rejectTransfer(proposal.id, note.trim());
      } else {
        await api.completeTransfer(proposal.id, note.trim());
      }
      const msg = `Transfer proposal #${proposal.id} marked ${action.toUpperCase()}.`;
      setBanner({ kind: "success", msg });
      announce(msg);
      setDialogTarget(null);
      setNote("");
      await loadProposals();
    } catch (err) {
      setBanner({
        kind: "error",
        msg: err instanceof ApiError ? err.message : "Action failed.",
      });
    } finally {
      setBusy(false);
    }
  };

  const canGenerate = user?.role === "supply_officer" || user?.role === "facility_manager";
  const isOfficer = user?.role === "supply_officer";

  return (
    <section>
      <h1>Smart Redistribution Queue</h1>
      <p className="page-subtitle">
        Constrained inter-facility stock transfers respecting donor safety stock, P10+buffer transit
        feasibility, shelf life, vehicle capacity, distance, and cold chain. Human approval required.
      </p>

      {banner && <StatusBanner kind={banner.kind} message={banner.msg} />}

      <div className="card filter-bar">
        <div className="field-group">
          <label className="field-label" htmlFor={statusId}>
            Proposal status
          </label>
          <select
            id={statusId}
            className="field-select"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All statuses</option>
            <option value="PROPOSED">Proposed</option>
            <option value="APPROVED">Approved</option>
            <option value="COMPLETED">Completed (simulated)</option>
            <option value="REJECTED">Rejected</option>
            <option value="EXPIRED">Expired</option>
          </select>
        </div>

        {canGenerate && (
          <button
            type="button"
            className="btn"
            disabled={busy}
            onClick={() => void handleGenerate()}
          >
            Generate Optimizer Proposals
          </button>
        )}
      </div>

      <div className="card">
        <h2>Transfer Proposal Queue</h2>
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
                  <tr key={p.id}>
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
                      <span className="mono-text">{p.batch_code}</span>
                      <div>
                        <strong>{p.quantity}</strong> {p.unit} ({p.expiry_units_rescued} expiring
                        rescued)
                      </div>
                    </td>
                    <td>
                      {p.distance_km.toFixed(1)} km / {p.eta_hours.toFixed(1)}h
                      <div className="kpi-detail">
                        {p.remaining_shelf_life_on_arrival_days}d shelf life on arrival
                      </div>
                    </td>
                    <td>
                      <RiskBadge level={p.risk_before} /> → <RiskBadge level={p.risk_after} />
                      <div className="kpi-detail">
                        {(p.stockout_prob_before * 100).toFixed(0)}% →{" "}
                        {(p.stockout_prob_after * 100).toFixed(0)}%
                      </div>
                    </td>
                    <td>
                      <strong className="mono-text">{p.status}</strong>
                      <div className="kpi-detail">Expires {p.expires_on_date}</div>
                    </td>
                    <td>
                      <div className="action-row">
                        <button
                          type="button"
                          className="btn btn-secondary"
                          onClick={() => setExpandedId((cur) => (cur === p.id ? null : p.id))}
                        >
                          {expandedId === p.id ? "Hide evidence" : "Evidence"}
                        </button>
                        {isOfficer && p.status === "PROPOSED" && (
                          <>
                            <button
                              type="button"
                              className="btn"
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
                              onClick={() => {
                                setNote("");
                                setDialogTarget({ proposal: p, action: "reject" });
                              }}
                            >
                              Reject
                            </button>
                          </>
                        )}
                        {isOfficer && p.status === "APPROVED" && (
                          <button
                            type="button"
                            className="btn"
                            onClick={() => {
                              setNote("");
                              setDialogTarget({ proposal: p, action: "complete" });
                            }}
                          >
                            Mark Completed
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {expandedId !== null &&
          items
            .filter((p) => p.id === expandedId)
            .map((p) => <EvidencePanel key={p.id} evidence={p.evidence} />)}

        <Pagination page={page} pageSize={20} total={total} onPageChange={setPage} />
      </div>

      <DecisionDialog
        open={dialogTarget !== null}
        title={
          dialogTarget
            ? `Confirm ${dialogTarget.action} for Proposal #${dialogTarget.proposal.id}`
            : ""
        }
        summary={
          dialogTarget
            ? `Transfer ${dialogTarget.proposal.quantity} ${dialogTarget.proposal.unit} of ` +
              `${dialogTarget.proposal.medicine_name} from ${dialogTarget.proposal.from_facility_name} ` +
              `to ${dialogTarget.proposal.to_facility_name}. All 7 hard constraints will be ` +
              `re-validated against live inventory before commit.`
            : ""
        }
        actionLabel={dialogTarget?.action ?? ""}
        requireReason={dialogTarget?.action === "reject"}
        note={note}
        busy={busy}
        onNoteChange={setNote}
        onConfirm={() => void handleConfirmDecision()}
        onClose={() => setDialogTarget(null)}
      />
    </section>
  );
}
