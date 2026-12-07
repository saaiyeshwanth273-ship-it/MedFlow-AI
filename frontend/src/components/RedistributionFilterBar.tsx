import { useId } from "react";

interface RedistributionFilterBarProps {
  statusFilter: string;
  canGenerate: boolean;
  busy: boolean;
  onStatusChange: (val: string) => void;
  onGenerate: () => void;
}

export function RedistributionFilterBar({
  statusFilter,
  canGenerate,
  busy,
  onStatusChange,
  onGenerate,
}: RedistributionFilterBarProps) {
  const statusId = useId();

  return (
    <div className="card filter-bar">
      <div className="field-group">
        <label className="field-label" htmlFor={statusId}>
          Proposal status
        </label>
        <select
          id={statusId}
          className="field-select"
          value={statusFilter}
          onChange={(e) => onStatusChange(e.target.value)}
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
        <button type="button" className="btn" disabled={busy} onClick={onGenerate}>
          Generate Optimizer Proposals
        </button>
      )}
    </div>
  );
}
