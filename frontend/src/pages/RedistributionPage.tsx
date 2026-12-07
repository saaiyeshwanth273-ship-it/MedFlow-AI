import { DecisionDialog } from "../components/DecisionDialog";
import { EvidencePanel } from "../components/EvidencePanel";
import { Pagination } from "../components/Pagination";
import { RedistributionFilterBar } from "../components/RedistributionFilterBar";
import { RedistributionTable } from "../components/RedistributionTable";
import { StatusBanner } from "../components/StatusBanner";
import { useAuth } from "../context/AuthContext";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import {
  useRedistributionQueue,
  type TransferDialogTarget,
} from "../hooks/useRedistributionQueue";

function getTransferDialogCopy(target: TransferDialogTarget | null) {
  if (!target) return { title: "", summary: "", actionLabel: "", requireReason: false };
  const { proposal: p, action } = target;
  return {
    title: `Confirm ${action} for Proposal #${p.id}`,
    summary:
      `Transfer ${p.quantity} ${p.unit} of ${p.medicine_name} from ${p.from_facility_name} ` +
      `to ${p.to_facility_name}. All 7 hard constraints will be re-validated against live ` +
      `inventory before commit.`,
    actionLabel: action,
    requireReason: action === "reject",
  };
}

export default function RedistributionPage() {
  useDocumentTitle("Stock Redistribution");
  const { user } = useAuth();
  const state = useRedistributionQueue();
  const canGenerate = user?.role === "supply_officer" || user?.role === "facility_manager";
  const isOfficer = user?.role === "supply_officer";
  const dialogCopy = getTransferDialogCopy(state.dialogTarget);

  return (
    <section>
      <h1>Smart Redistribution Queue</h1>
      <p className="page-subtitle">
        Constrained inter-facility stock transfers respecting donor safety stock, P10+buffer transit
        feasibility, shelf life, vehicle capacity, distance, and cold chain. Human approval required.
      </p>
      {state.banner && <StatusBanner kind={state.banner.kind} message={state.banner.msg} />}
      {state.loading && !state.banner && (
        <StatusBanner kind="info" message="Loading transfer proposals..." />
      )}
      <RedistributionFilterBar
        statusFilter={state.statusFilter}
        canGenerate={canGenerate}
        busy={state.busy}
        onStatusChange={state.onStatusChange}
        onGenerate={() => void state.handleGenerate()}
      />
      <div className="card">
        <h2>Transfer Proposal Queue</h2>
        <RedistributionTable
          items={state.items}
          expandedId={state.expandedId}
          canGenerate={canGenerate}
          isOfficer={isOfficer}
          onToggleEvidence={state.toggleEvidence}
          onOpenDecision={state.openDecision}
        />
        {state.expandedId !== null &&
          state.items
            .filter((p) => p.id === state.expandedId)
            .map((p) => <EvidencePanel key={p.id} evidence={p.evidence} />)}
        <Pagination page={state.page} pageSize={20} total={state.total} onPageChange={state.setPage} />
      </div>
      <DecisionDialog
        open={state.dialogTarget !== null}
        {...dialogCopy}
        note={state.note}
        busy={state.busy}
        onNoteChange={state.setNote}
        onConfirm={() => void state.handleConfirmDecision()}
        onClose={state.closeDecision}
      />
    </section>
  );
}
