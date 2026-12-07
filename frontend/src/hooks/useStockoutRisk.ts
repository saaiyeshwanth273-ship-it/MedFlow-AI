import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { StockoutProjectionResponse, StockoutRiskItem } from "../api/types";
import { useLiveAnnouncer } from "../context/LiveAnnouncerContext";
import { getErrorMessage } from "../utils/errors";
import { useDebouncedValue } from "./useDebouncedValue";
import { useFacilities } from "./useFacilities";

export type StockoutSortKey = "risk" | "days_to_stockout" | "probability" | "usable_stock";

export function useStockoutRisk() {
  const { announce } = useLiveAnnouncer();
  const facilities = useFacilities("main");

  const [items, setItems] = useState<StockoutRiskItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [searchInput, setSearchInput] = useState("");
  const debouncedSearch = useDebouncedValue(searchInput, 250);
  const [facilityFilter, setFacilityFilter] = useState("");
  const [riskFilter, setRiskFilter] = useState("");
  const [sortBy, setSortBy] = useState<StockoutSortKey>("risk");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [selectedProj, setSelectedProj] = useState<StockoutProjectionResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const requestKey = `${facilityFilter}|${riskFilter}|${debouncedSearch}|${sortBy}|${sortDir}|${page}`;
  const loading = loadedKey !== requestKey;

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
          setError(getErrorMessage(err, "Failed to load stockout risks."));
          setLoadedKey(requestKey);
        }
      });
    return () => {
      active = false;
    };
  }, [facilityFilter, riskFilter, debouncedSearch, sortBy, sortDir, page, requestKey, announce]);

  const toggleSort = useCallback(
    (col: StockoutSortKey) => {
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

  const loadProjection = useCallback(
    async (row: StockoutRiskItem) => {
      try {
        const proj = await api.getProjection(row.facility_id, row.medicine_id, "main");
        setSelectedProj(proj);
        announce(`Opened 60-day projection for ${row.medicine_name} at ${row.facility_name}.`);
      } catch (err) {
        setError(getErrorMessage(err, "Failed to load projection."));
      }
    },
    [announce],
  );

  return {
    facilities,
    items,
    total,
    page,
    setPage,
    searchInput,
    facilityFilter,
    riskFilter,
    sortBy,
    sortDir,
    selectedProj,
    error,
    loading,
    onSearchChange: (val: string) => {
      setSearchInput(val);
      setPage(1);
    },
    onFacilityChange: (val: string) => {
      setFacilityFilter(val);
      setPage(1);
    },
    onRiskChange: (val: string) => {
      setRiskFilter(val);
      setPage(1);
    },
    toggleSort,
    loadProjection,
  };
}
