import { useCallback, useEffect, useId, useState } from "react";
import { api, ApiError } from "../api/client";
import type {
  FacilityItem,
  StockoutProjectionResponse,
  StockoutRiskItem,
} from "../api/types";
import { EvidencePanel } from "../components/EvidencePanel";
import { Pagination } from "../components/Pagination";
import { ProjectionChart } from "../components/ProjectionChart";
import { RiskBadge } from "../components/RiskBadge";
import { StatusBanner } from "../components/StatusBanner";
import { useLiveAnnouncer } from "../context/LiveAnnouncerContext";
import { useDebouncedValue } from "../hooks/useDebouncedValue";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { formatProbPct } from "../utils/format";

type SortKey = "risk" | "days_to_stockout" | "probability" | "usable_stock";

export default function StockoutRiskPage() {
  useDocumentTitle("Stockout Risk");
  const { announce } = useLiveAnnouncer();
  const searchId = useId();
  const facId = useId();
  const riskId = useId();

  const [facilities, setFacilities] = useState<FacilityItem[]>([]);
  const [items, setItems] = useState<StockoutRiskItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [searchInput, setSearchInput] = useState("");
  const debouncedSearch = useDebouncedValue(searchInput, 250);
  const [facilityFilter, setFacilityFilter] = useState("");
  const [riskFilter, setRiskFilter] = useState("");
  const [sortBy, setSortBy] = useState<SortKey>("risk");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [selectedProj, setSelectedProj] = useState<StockoutProjectionResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const requestKey = `${facilityFilter}|${riskFilter}|${debouncedSearch}|${sortBy}|${sortDir}|${page}`;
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
      .getStockoutRisks({
        scenario: "main",
        facility_id: facilityFilter ? Number(facilityFilter) : undefined,
        risk_level: riskFilter || undefined,
        search: debouncedSearch || undefined,
        sort_by: sortBy,
        sort_dir: sortDir,
        page,
        page_size: 20,
      })
      .then((res) => {
        if (!active) return;
        setItems(res.items);
        setTotal(res.total);
        setError(null);
        setLoadedKey(requestKey);
        announce(`Loaded ${res.items.length} of ${res.total} stockout risk records.`);
      })
      .catch((err: unknown) => {
        if (active) {
          setError(err instanceof ApiError ? err.message : "Failed to load stockout risks.");
          setLoadedKey(requestKey);
        }
      });
    return () => {
      active = false;
    };
  }, [facilityFilter, riskFilter, debouncedSearch, sortBy, sortDir, page, requestKey, announce]);

  const toggleSort = useCallback(
    (col: SortKey) => {
      if (sortBy === col) {
        setSortDir((prev) => (prev === "asc" ? "desc" : "asc"));
      } else {
        setSortBy(col);
        setSortDir("asc");
      }
      setPage(1);
    },
    [sortBy],
  );

  const loadProjection = async (row: StockoutRiskItem) => {
    try {
      const proj = await api.getProjection(row.facility_id, row.medicine_id, "main");
      setSelectedProj(proj);
      announce(`Opened 60-day projection for ${row.medicine_name} at ${row.facility_name}.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load projection.");
    }
  };

  const ariaSort = (col: SortKey): "ascending" | "descending" | "none" => {
    if (sortBy !== col) return "none";
    return sortDir === "asc" ? "ascending" : "descending";
  };

  return (
    <section>
      <h1>Predictive Stockout Risk</h1>
      <p className="page-subtitle">
        Adaptive demand forecasting (damped Holt-Winters, Croston-SBA, EWMA) with FEFO usable-only
        depletion and 500-trial seeded Monte Carlo stockout probability.
      </p>

      {error && <StatusBanner kind="error" message={error} />}
      {loading && !error && <StatusBanner kind="info" message="Loading stockout risk predictions..." />}

      <div className="card filter-bar" role="search" aria-label="Filter stockout risk records">
        <div className="field-group">
          <label className="field-label" htmlFor={searchId}>
            Search facility or medicine
          </label>
          <input
            id={searchId}
            type="search"
            className="field-input"
            value={searchInput}
            onChange={(e) => {
              setSearchInput(e.target.value);
              setPage(1);
            }}
            placeholder="e.g. Amoxicillin or PHC"
          />
        </div>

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
          <label className="field-label" htmlFor={riskId}>
            Risk level
          </label>
          <select
            id={riskId}
            className="field-select"
            value={riskFilter}
            onChange={(e) => {
              setRiskFilter(e.target.value);
              setPage(1);
            }}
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

      {selectedProj && (
        <div>
          <ProjectionChart data={selectedProj} />
          <div className="card">
            <EvidencePanel evidence={selectedProj.evidence} />
          </div>
        </div>
      )}

      <div className="card">
        <div className="table-scroll">
          <table className="data-table">
            <caption>Facility-medicine stockout risk predictions</caption>
            <thead>
              <tr>
                <th scope="col">Facility</th>
                <th scope="col">Medicine</th>
                <th scope="col" aria-sort={ariaSort("usable_stock")}>
                  <button type="button" className="sort-btn" onClick={() => toggleSort("usable_stock")}>
                    Usable Stock
                  </button>
                </th>
                <th scope="col" aria-sort={ariaSort("days_to_stockout")}>
                  <button
                    type="button"
                    className="sort-btn"
                    onClick={() => toggleSort("days_to_stockout")}
                  >
                    Depletion (P50 / P10–P90)
                  </button>
                </th>
                <th scope="col" aria-sort={ariaSort("probability")}>
                  <button type="button" className="sort-btn" onClick={() => toggleSort("probability")}>
                    Stockout Prob.
                  </button>
                </th>
                <th scope="col" aria-sort={ariaSort("risk")}>
                  <button type="button" className="sort-btn" onClick={() => toggleSort("risk")}>
                    Risk
                  </button>
                </th>
                <th scope="col">Model &amp; Flags</th>
                <th scope="col">Projection</th>
              </tr>
            </thead>
            <tbody>
              {!loading && items.length === 0 ? (
                <tr>
                  <td colSpan={8}>No stockout risk records match the current filters.</td>
                </tr>
              ) : (
                items.map((row) => (
                <tr key={`${row.facility_id}-${row.medicine_id}`}>
                  <td>{row.facility_name}</td>
                  <td>{row.medicine_name}</td>
                  <td>
                    {row.usable_stock} {row.unit}
                    {row.expired_stock_excluded > 0 && (
                      <div className="kpi-detail">
                        ({row.expired_stock_excluded} expired excluded)
                      </div>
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
                    <button
                      type="button"
                      className="btn btn-secondary"
                      onClick={() => void loadProjection(row)}
                    >
                      Inspect chart
                    </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        <Pagination page={page} pageSize={20} total={total} onPageChange={setPage} />
      </div>
    </section>
  );
}
