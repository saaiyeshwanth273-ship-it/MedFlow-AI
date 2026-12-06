import { useId } from "react";
import { AccessibleDialog } from "./AccessibleDialog";

export function DecisionDialog({
  open,
  title,
  summary,
  actionLabel,
  requireReason,
  note,
  busy,
  onNoteChange,
  onConfirm,
  onClose,
}: {
  open: boolean;
  title: string;
  summary: string;
  actionLabel: string;
  requireReason: boolean;
  note: string;
  busy: boolean;
  onNoteChange: (val: string) => void;
  onConfirm: () => void;
  onClose: () => void;
}) {
  const noteId = useId();
  return (
    <AccessibleDialog open={open} title={title} onClose={onClose}>
      <p>{summary}</p>
      <div className="field-group">
        <label className="field-label" htmlFor={noteId}>
          Decision note {requireReason ? "(required, min 3 chars)" : "(optional)"}
        </label>
        <textarea
          id={noteId}
          className="field-textarea"
          rows={3}
          value={note}
          onChange={(e) => onNoteChange(e.target.value)}
        />
      </div>
      <div className="action-row">
        <button type="button" className="btn" disabled={busy} onClick={onConfirm}>
          Confirm {actionLabel}
        </button>
        <button type="button" className="btn btn-secondary" onClick={onClose}>
          Cancel
        </button>
      </div>
    </AccessibleDialog>
  );
}
