import type { StockoutRiskItem } from "../api/types";
import type { StockoutSortKey } from "../hooks/useStockoutRisk";
import { formatProbPct } from "../utils/format";
import { RiskBadge } from "./RiskBadge";

interface HeaderProps {
  sortBy: StockoutSortKey;
  sortDir: "asc" | "desc";
  onToggleSort: (col: StockoutSortKey) => void;
}

function getAriaSort(
  sortBy: StockoutSortKey,
  sortDir: "asc" | "desc",
  col: StockoutSortKey,
): "ascending" | "descending" | "none" {
  if (sortBy !== col) return "none";
  return sortDir === "asc" ? "ascending" : "descending";
}

function StockoutTableHeader({ sortBy, sortDir, onToggleSort }: HeaderProps) {
  return (
    <thead>
      <tr>
        <th scope="col">Facility</th>
        <th scope="col">Medicine</th>
        <th scope="col" aria-sort={getAriaSort(sortBy, sortDir, "usable_stock")}>
          <button type="button" className="sort-btn" onClick={() => onToggleSort("usable_stock")}>
            Usable Stock
          </button>
        </th>
        <th scope="col" aria-sort={getAriaSort(sortBy, sortDir, "days_to_stockout")}>
          <button
            type="button"
            className="sort-btn"
            onClick={() => onToggleSort("days_to_stockout")}
          >
            Depletion (P50 / P10–P90)
          </button>
        </th>
        <th scope="col" aria-sort={getAriaSort(sortBy, sortDir, "probability")}>
          <button type="button" className="sort-btn" onClick={() => onToggleSort("probability")}>
            Stockout Prob.
          </button>
        </th>
        <th scope="col" aria-sort={getAriaSort(sortBy, sortDir, "risk")}>
          <button type="button" className="sort-btn" onClick={() => onToggleSort("risk")}>
            Risk
          </button>
        </th>
        <th scope="col">Model &amp; Flags</th>
        <th scope="col">Projection</th>
      </tr>
    </thead>
  );
}

function StockoutRiskRow({
  row,
  onInspect,
}: {
  row: StockoutRiskItem;
  onInspect: (row: StockoutRiskItem) => void;
}) {
  return (
    <tr>
      <td>{row.facility_name}</td>
      <td>{row.medicine_name}</td>
      <td>
        {row.usable_stock} {row.unit}
        {row.expired_stock_excluded > 0 && (
          <div className="kpi-detail">({row.expired_stock_excluded} expired excluded)</div>
        )}
      </td>
      <td>
        {row.days_to_stockout_label}
        {!row.censored_p50 && row.days_to_stockout_p10 !== null && (
          <div className="kpi-detail">
            P10: {row.days_to_stockout_p10.toFixed(1)}d / P90:{" "}
            {row.censored_p90 || row.days_to_stockout_p90 === null
              ? `>${row.horizon_days}d`
              : `${row.days_to_stockout_p90.toFixed(1)}d`}
          </div>
        )}
      </td>
      <td>{formatProbPct(row.stockout_probability)}</td>
      <td>
        <RiskBadge level={row.risk_level} />
      </td>
      <td>
        <span className="mono-text">{row.forecast_method}</span>
        {row.data_quality_flags.length > 0 && (
          <div className="kpi-detail">{row.data_quality_flags.join(", ")}</div>
        )}
      </td>
      <td>
        <button type="button" className="btn btn-secondary" onClick={() => onInspect(row)}>
          Inspect chart
        </button>
      </td>
    </tr>
  );
}

interface TableProps {
  items: StockoutRiskItem[];
  loading: boolean;
  sortBy: StockoutSortKey;
  sortDir: "asc" | "desc";
  onToggleSort: (col: StockoutSortKey) => void;
  onInspect: (row: StockoutRiskItem) => void;
}

export function StockoutRiskTable(props: TableProps) {
  return (
    <div className="table-scroll">
      <table className="data-table">
        <caption>Facility-medicine stockout risk predictions</caption>
        <StockoutTableHeader
          sortBy={props.sortBy}
          sortDir={props.sortDir}
          onToggleSort={props.onToggleSort}
        />
        <tbody>
          {!props.loading && props.items.length === 0 ? (
            <tr>
              <td colSpan={8}>No stockout risk records match the current filters.</td>
            </tr>
          ) : (
            props.items.map((row) => (
              <StockoutRiskRow
                key={`${row.facility_id}-${row.medicine_id}`}
                row={row}
                onInspect={props.onInspect}
              />
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}
