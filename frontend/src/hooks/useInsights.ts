import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { InsightItem } from "../api/types";
import { getErrorMessage } from "../utils/errors";

export function useInsights() {
  const [riskFilter, setRiskFilter] = useState("");
  const [page, setPage] = useState(1);
  const [items, setItems] = useState<InsightItem[]>([]);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const requestKey = `${riskFilter}|${page}`;
  const loading = loadedKey !== requestKey;

  useEffect(() => {
    let active = true;
    api
      .getInsights({
        scenario: "main",
        risk_level: riskFilter || undefined,
        page,
        page_size: 10,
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
          setError(getErrorMessage(err, "Failed to load insights."));
          setLoadedKey(requestKey);
        }
      });
    return () => {
      active = false;
    };
  }, [riskFilter, page, requestKey]);

  const onRiskChange = (value: string) => {
    setRiskFilter(value);
    setPage(1);
  };

  return { riskFilter, onRiskChange, page, setPage, items, total, error, loading };
}
