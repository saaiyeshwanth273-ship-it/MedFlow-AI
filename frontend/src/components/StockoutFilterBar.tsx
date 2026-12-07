import { useId } from "react";
import type { FacilityItem } from "../api/types";

interface StockoutFilterBarProps {
  facilities: FacilityItem[];
  searchInput: string;
  facilityFilter: string;
  riskFilter: string;
  onSearchChange: (val: string) => void;
  onFacilityChange: (val: string) => void;
  onRiskChange: (val: string) => void;
}

export function StockoutFilterBar(props: StockoutFilterBarProps) {
  const searchId = useId();
  const facId = useId();
  const riskId = useId();

  return (
    <div className="card filter-bar" role="search" aria-label="Filter stockout risk records">
      <div className="field-group">
        <label className="field-label" htmlFor={searchId}>
          Search facility or medicine
        </label>
        <input
          id={searchId}
          type="search"
          className="field-input"
          value={props.searchInput}
          onChange={(e) => props.onSearchChange(e.target.value)}
          placeholder="e.g. Amoxicillin or PHC"
        />
      </div>
      <div className="field-group">
        <label className="field-label" htmlFor={facId}>Facility</label>
        <select
          id={facId}
          className="field-select"
          value={props.facilityFilter}
          onChange={(e) => props.onFacilityChange(e.target.value)}
        >
          <option value="">All facilities</option>
          {props.facilities.map((f) => (
            <option key={f.id} value={String(f.id)}>{f.name}</option>
          ))}
        </select>
      </div>
      <div className="field-group">
        <label className="field-label" htmlFor={riskId}>Risk level</label>
        <select
          id={riskId}
          className="field-select"
          value={props.riskFilter}
          onChange={(e) => props.onRiskChange(e.target.value)}
        >
          <option value="">All risk tiers</option>
          <option value="CRITICAL">Critical</option>
          <option value="HIGH">High</option>
          <option value="MEDIUM">Medium</option>
          <option value="LOW">Low</option>
          <option value="UNKNOWN">Unknown (insufficient history)</option>
        </select>
      </div>
    </div>
  );
}
