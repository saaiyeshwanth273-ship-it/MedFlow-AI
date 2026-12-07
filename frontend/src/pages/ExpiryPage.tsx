import { useEffect, useId, useState } from "react";
import { api, ApiError } from "../api/client";
import type { ExpiryRiskItem, FacilityItem } from "../api/types";
import { Pagination } from "../components/Pagination";
import { StatusBanner } from "../components/StatusBanner";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

export default function ExpiryPage() {
  useDocumentTitle("Medicine Expiry Intelligence");
  const facId = useId();
  const actId = useId();
  const atRiskId = useId();

  const [facilities, setFacilities] = useState<FacilityItem[]>([]);
  const [items, setItems] = useState<ExpiryRiskItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [facilityFilter, setFacilityFilter] = useState("");
  const [actionFilter, setActionFilter] = useState("");
  const [onlyAtRisk, setOnlyAtRisk] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const requestKey = `${facilityFilter}|${actionFilter}|${onlyAtRisk}|${page}`;
  const loading = loadedKey !== requestKey;

  useEffect(() => {
    api
      .getFacilities("main")
      .then((res) => setFacilities(res.items))
      .catch(() => {});
  }, []);

  useEffect(() => {
    let active = true;
    api
      .getExpiryRisks({
        scenario: "main",
        facility_id: facilityFilter ? Number(facilityFilter) : undefined,
        action: actionFilter || undefined,
        only_at_risk: onlyAtRisk,
        page,
        page_size: 25,
      })
      .then((res) => {
        if (!active) return;
        setItems(res.items);
        setTotal(res.total);
        setError(null);
        setLoadedKey(requestKey);
      })
      .catch((err: unknown) => {
        if (active) {
          setError(err instanceof ApiError ? err.message : "Failed to load expiry data.");
          setLoadedKey(requestKey);
        }
      });
    return () => {
      active = false;
    };
  }, [facilityFilter, actionFilter, onlyAtRisk, page, requestKey]);

  return (
    <section>
      <h1>Medicine Expiry Intelligence</h1>
      <p className="page-subtitle">
        Batch-level FEFO consumption projection flagging units and cost at risk of expiring unused.
      </p>

      {error && <StatusBanner kind="error" message={error} />}
      {loading && !error && <StatusBanner kind="info" message="Loading expiry risk projections..." />}

      <div className="card filter-bar">
        <div className="field-group">
          <label className="field-label" htmlFor={facId}>
            Facility
          </label>
          <select
            id={facId}
            className="field-select"
            value={facilityFilter}
            onChange={(e) => {
              setFacilityFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All facilities</option>
            {facilities.map((f) => (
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
            value={actionFilter}
            onChange={(e) => {
              setActionFilter(e.target.value);
              setPage(1);
            }}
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
              checked={onlyAtRisk}
              onChange={(e) => {
                setOnlyAtRisk(e.target.checked);
                setPage(1);
              }}
            />{" "}
            Show only batches with units at expiry risk
          </label>
        </div>
      </div>

      <div className="card">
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
                items.map((row) => (
                <tr key={row.batch_id}>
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
                  <td className="nowrap">
                    $
                    {row.cost_at_risk.toLocaleString(undefined, {
                      minimumFractionDigits: 2,
                      maximumFractionDigits: 2,
                    })}
                  </td>
                  <td>
                    <span className="tag-chip nowrap">{row.recommended_action}</span>
                  </td>
                </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        <Pagination page={page} pageSize={25} total={total} onPageChange={setPage} />
      </div>
    </section>
  );
}
