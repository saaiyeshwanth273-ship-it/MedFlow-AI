import type { ExpiryRiskItem } from "../api/types";
import { formatUsd } from "../utils/format";

function ExpiryRow({ row }: { row: ExpiryRiskItem }) {
  return (
    <tr>
      <td className="mono-text nowrap">{row.batch_code}</td>
      <td>{row.facility_name}</td>
      <td>{row.medicine_name}</td>
      <td className="nowrap">{row.expiry_date}</td>
      <td className="nowrap">
        {row.days_to_expiry <= 0 ? "Expired" : `${row.days_to_expiry}d`}
      </td>
      <td>
        {row.projected_consumed_before_expiry.toFixed(1)} {row.unit}
      </td>
      <td>
        <strong>{row.units_at_risk}</strong> {row.unit}
      </td>
      <td className="nowrap">{formatUsd(row.cost_at_risk)}</td>
      <td>
        <span className="tag-chip nowrap">{row.recommended_action}</span>
      </td>
    </tr>
  );
}

export function ExpiryTable({ items, loading }: { items: ExpiryRiskItem[]; loading: boolean }) {
  return (
    <div className="table-scroll">
      <table className="data-table">
        <caption>Batch-level expiry projections sorted by avoidable wastage cost</caption>
        <thead>
          <tr>
            <th scope="col">Batch</th>
            <th scope="col">Facility</th>
            <th scope="col">Medicine</th>
            <th scope="col">Expiry Date</th>
            <th scope="col">Days Left</th>
            <th scope="col">Projected Used</th>
            <th scope="col">Units at Risk</th>
            <th scope="col">Cost at Risk</th>
            <th scope="col">Recommended Action</th>
          </tr>
        </thead>
        <tbody>
          {!loading && items.length === 0 ? (
            <tr>
              <td colSpan={9}>No expiry batches match the current filters.</td>
            </tr>
          ) : (
            items.map((row) => <ExpiryRow key={row.batch_id} row={row} />)
          )}
        </tbody>
      </table>
    </div>
  );
}
