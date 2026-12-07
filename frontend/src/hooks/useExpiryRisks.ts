import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { ExpiryRiskItem } from "../api/types";
import { getErrorMessage } from "../utils/errors";
import { useFacilities } from "./useFacilities";

export function useExpiryRisks() {
  const facilities = useFacilities("main");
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
          setError(getErrorMessage(err, "Failed to load expiry data."));
          setLoadedKey(requestKey);
        }
      });
    return () => {
      active = false;
    };
  }, [facilityFilter, actionFilter, onlyAtRisk, page, requestKey]);

  return {
    facilities,
    items,
    total,
    page,
    setPage,
    facilityFilter,
    actionFilter,
    onlyAtRisk,
    error,
    loading,
    onFacilityChange: (val: string) => {
      setFacilityFilter(val);
      setPage(1);
    },
    onActionChange: (val: string) => {
      setActionFilter(val);
      setPage(1);
    },
    onOnlyAtRiskChange: (checked: boolean) => {
      setOnlyAtRisk(checked);
      setPage(1);
    },
  };
}
