import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { TransferProposalItem } from "../api/types";
import type { TransferDecisionAction } from "../components/RedistributionTable";
import { useLiveAnnouncer } from "../context/LiveAnnouncerContext";
import { getErrorMessage } from "../utils/errors";
import type { BannerMessage } from "./useDemoScenario";

export interface TransferDialogTarget {
  proposal: TransferProposalItem;
  action: TransferDecisionAction;
}

export function useRedistributionQueue() {
  const { announce } = useLiveAnnouncer();

  const [items, setItems] = useState<TransferProposalItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState("");
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [banner, setBanner] = useState<BannerMessage | null>(null);
  const [dialogTarget, setDialogTarget] = useState<TransferDialogTarget | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const requestKey = `${statusFilter}|${page}`;
  const loading = loadedKey !== requestKey;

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
      setBanner({ kind: "error", msg: getErrorMessage(err, "Failed to load transfer proposals.") });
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
        setLoadedKey(requestKey);
      })
      .catch((err: unknown) => {
        if (active) {
          setBanner({
            kind: "error",
            msg: getErrorMessage(err, "Failed to load transfer proposals."),
          });
          setLoadedKey(requestKey);
        }
      });
    return () => {
      active = false;
    };
  }, [statusFilter, page, requestKey]);

  const handleGenerate = async () => {
    setBusy(true);
    try {
      const res = await api.generateTransfers("main");
      const msg = `Generated ${res.created_count} new proposals (${res.skipped_duplicates} active duplicates skipped).`;
      setBanner({ kind: "success", msg });
      announce(msg);
      await loadProposals();
    } catch (err) {
      setBanner({ kind: "error", msg: getErrorMessage(err, "Failed to generate proposals.") });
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
      if (action === "approve") await api.approveTransfer(proposal.id, note.trim());
      else if (action === "reject") await api.rejectTransfer(proposal.id, note.trim());
      else await api.completeTransfer(proposal.id, note.trim());
      const msg = `Transfer proposal #${proposal.id} marked ${action.toUpperCase()}.`;
      setBanner({ kind: "success", msg });
      announce(msg);
      setDialogTarget(null);
      setNote("");
      await loadProposals();
    } catch (err) {
      setBanner({ kind: "error", msg: getErrorMessage(err, "Action failed.") });
    } finally {
      setBusy(false);
    }
  };

  return {
    items,
    total,
    page,
    setPage,
    statusFilter,
    onStatusChange: (val: string) => {
      setStatusFilter(val);
      setPage(1);
    },
    expandedId,
    toggleEvidence: (id: number) => setExpandedId((cur) => (cur === id ? null : id)),
    banner,
    dialogTarget,
    openDecision: (proposal: TransferProposalItem, action: TransferDecisionAction) => {
      setNote("");
      setDialogTarget({ proposal, action });
    },
    closeDecision: () => setDialogTarget(null),
    note,
    setNote,
    busy,
    loading,
    handleGenerate,
    handleConfirmDecision,
  };
}
