import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type {
  ProcurementProposalItem,
  ProcurementRecommendationItem,
} from "../api/types";
import { useLiveAnnouncer } from "../context/LiveAnnouncerContext";
import { getErrorMessage } from "../utils/errors";
import type { BannerMessage } from "./useDemoScenario";

export interface ProcurementDialogTarget {
  proposal: ProcurementProposalItem;
  action: "approve" | "reject";
}

export function useProcurementPlan() {
  const { announce } = useLiveAnnouncer();

  const [recs, setRecs] = useState<ProcurementRecommendationItem[]>([]);
  const [recTotal, setRecTotal] = useState(0);
  const [recPage, setRecPage] = useState(1);
  const [proposals, setProposals] = useState<ProcurementProposalItem[]>([]);
  const [banner, setBanner] = useState<BannerMessage | null>(null);
  const [dialogTarget, setDialogTarget] = useState<ProcurementDialogTarget | null>(null);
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
      setBanner({ kind: "error", msg: getErrorMessage(err, "Failed to load procurement plan.") });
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
            msg: getErrorMessage(err, "Failed to load procurement plan."),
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
        msg: getErrorMessage(err, "Failed to create procurement proposal."),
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
      setBanner({ kind: "error", msg: getErrorMessage(err, "Decision failed.") });
    } finally {
      setBusy(false);
    }
  };

  return {
    recs,
    recTotal,
    recPage,
    setRecPage,
    proposals,
    banner,
    dialogTarget,
    openDecision: (proposal: ProcurementProposalItem, action: "approve" | "reject") => {
      setNote("");
      setDialogTarget({ proposal, action });
    },
    closeDecision: () => setDialogTarget(null),
    note,
    setNote,
    busy,
    loading,
    handleRequestOrder,
    handleDecision,
  };
}
