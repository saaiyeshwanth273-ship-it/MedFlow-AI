import { DecisionDialog } from "../components/DecisionDialog";
import { Pagination } from "../components/Pagination";
import {
  ProcurementProposalsTable,
  ProcurementRecommendationsTable,
} from "../components/ProcurementTables";
import { StatusBanner } from "../components/StatusBanner";
import { useAuth } from "../context/AuthContext";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import {
  useProcurementPlan,
  type ProcurementDialogTarget,
} from "../hooks/useProcurementPlan";

function getProcurementDialogCopy(target: ProcurementDialogTarget | null) {
  if (!target) return { title: "", summary: "", actionLabel: "", requireReason: false };
  const { proposal: p, action } = target;
  return {
    title: `Confirm ${action} for Procurement #${p.id}`,
    summary: `Order ${p.recommended_quantity} ${p.unit} of ${p.medicine_name} for ${p.facility_name}.`,
    actionLabel: action,
    requireReason: action === "reject",
  };
}

export default function ProcurementPage() {
  useDocumentTitle("Procurement Planning");
  const { user } = useAuth();
  const state = useProcurementPlan();
  const canCreate = user?.role === "supply_officer" || user?.role === "facility_manager";
  const isOfficer = user?.role === "supply_officer";
  const dialogCopy = getProcurementDialogCopy(state.dialogTarget);

  return (
    <section>
      <h1>Intelligent Procurement Planning</h1>
      <p className="page-subtitle">
        Computed strictly AFTER redistribution so approved inbound transfers reduce external
        purchasing. Respects unified safety stock, MOQ, pack size, shelf life, and storage limits.
      </p>
      {state.banner && <StatusBanner kind={state.banner.kind} message={state.banner.msg} />}
      {state.loading && !state.banner && (
        <StatusBanner kind="info" message="Loading procurement plan..." />
      )}
      <div className="card">
        <h2>Recommended External Orders</h2>
        <ProcurementRecommendationsTable
          recs={state.recs}
          canCreate={canCreate}
          busy={state.busy}
          user={user}
          onDraftOrder={(rec) => void state.handleRequestOrder(rec)}
        />
        <Pagination page={state.recPage} pageSize={20} total={state.recTotal} onPageChange={state.setRecPage} />
      </div>
      <div className="card">
        <h2>Procurement Proposal Queue</h2>
        <ProcurementProposalsTable
          proposals={state.proposals}
          isOfficer={isOfficer}
          user={user}
          onOpenDecision={state.openDecision}
        />
      </div>
      <DecisionDialog
        open={state.dialogTarget !== null}
        {...dialogCopy}
        note={state.note}
        busy={state.busy}
        onNoteChange={state.setNote}
        onConfirm={() => void state.handleDecision()}
        onClose={state.closeDecision}
      />
    </section>
  );
}
