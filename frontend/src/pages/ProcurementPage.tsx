import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../api/client";
import type {
  ProcurementProposalItem,
  ProcurementRecommendationItem,
} from "../api/types";
import { DecisionDialog } from "../components/DecisionDialog";
import { Pagination } from "../components/Pagination";
import {
  ProcurementProposalsTable,
  ProcurementRecommendationsTable,
} from "../components/ProcurementTables";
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
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const requestKey = String(recPage);
  const loading = loadedKey !== requestKey;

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
        setLoadedKey(requestKey);
      })
      .catch((err: unknown) => {
        if (active) {
          setBanner({
            kind: "error",
            msg: err instanceof ApiError ? err.message : "Failed to load procurement plan.",
          });
          setLoadedKey(requestKey);
        }
      });
    return () => {
      active = false;
    };
  }, [recPage, requestKey]);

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
      {loading && !banner && <StatusBanner kind="info" message="Loading procurement plan..." />}

      <div className="card">
        <h2>Recommended External Orders</h2>
        <ProcurementRecommendationsTable
          recs={recs}
          canCreate={canCreate}
          busy={busy}
          user={user}
          onDraftOrder={(rec) => void handleRequestOrder(rec)}
        />
        <Pagination page={recPage} pageSize={20} total={recTotal} onPageChange={setRecPage} />
      </div>

      <div className="card">
        <h2>Procurement Proposal Queue</h2>
        <ProcurementProposalsTable
          proposals={proposals}
          isOfficer={isOfficer}
          user={user}
          onOpenDecision={(proposal, action) => {
            setNote("");
            setDialogTarget({ proposal, action });
          }}
        />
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
