import { useId } from "react";
import type { FacilityItem } from "../api/types";

interface ExpiryFilterBarProps {
  facilities: FacilityItem[];
  facilityFilter: string;
  actionFilter: string;
  onlyAtRisk: boolean;
  onFacilityChange: (val: string) => void;
  onActionChange: (val: string) => void;
  onOnlyAtRiskChange: (checked: boolean) => void;
}

export function ExpiryFilterBar(props: ExpiryFilterBarProps) {
  const facId = useId();
  const actId = useId();
  const atRiskId = useId();

  return (
    <div className="card filter-bar">
      <div className="field-group">
        <label className="field-label" htmlFor={facId}>
          Facility
        </label>
        <select
          id={facId}
          className="field-select"
          value={props.facilityFilter}
          onChange={(e) => props.onFacilityChange(e.target.value)}
        >
          <option value="">All facilities</option>
          {props.facilities.map((f) => (
            <option key={f.id} value={String(f.id)}>
              {f.name}
            </option>
          ))}
        </select>
      </div>

      <div className="field-group">
        <label className="field-label" htmlFor={actId}>
          Recommended action
        </label>
        <select
          id={actId}
          className="field-select"
          value={props.actionFilter}
          onChange={(e) => props.onActionChange(e.target.value)}
        >
          <option value="">All actions</option>
          <option value="REDISTRIBUTE">Redistribute</option>
          <option value="PRIORITISE_USE">Prioritise use</option>
          <option value="REDUCE_NEXT_ORDER">Reduce next order</option>
          <option value="FLAG_FOR_DISPOSAL">Flag for approved disposal</option>
          <option value="NO_ACTION">No action</option>
        </select>
      </div>

      <div className="field-group">
        <label className="field-label" htmlFor={atRiskId}>
          <input
            id={atRiskId}
            type="checkbox"
            checked={props.onlyAtRisk}
            onChange={(e) => props.onOnlyAtRiskChange(e.target.checked)}
          />{" "}
          Show only batches with units at expiry risk
        </label>
      </div>
    </div>
  );
}
