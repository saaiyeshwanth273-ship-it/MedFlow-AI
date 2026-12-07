import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { AuditLogItem } from "../api/types";
import { getErrorMessage } from "../utils/errors";

export function useAuditLogs(isOfficer: boolean) {
  const [actionFilter, setActionFilter] = useState("");
  const [outcomeFilter, setOutcomeFilter] = useState("");
  const [page, setPage] = useState(1);
  const [items, setItems] = useState<AuditLogItem[]>([]);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const requestKey = `${actionFilter}|${outcomeFilter}|${page}`;
  const loading = isOfficer && loadedKey !== requestKey;

  useEffect(() => {
    if (!isOfficer) return;
    let active = true;
    api
      .getAuditLogs({
        action: actionFilter || undefined,
        outcome: outcomeFilter || undefined,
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
          setError(getErrorMessage(err, "Failed to load audit log."));
          setLoadedKey(requestKey);
        }
      });
    return () => {
      active = false;
    };
  }, [isOfficer, actionFilter, outcomeFilter, page, requestKey]);

  const onActionChange = (value: string) => {
    setActionFilter(value);
    setPage(1);
  };

  const onOutcomeChange = (value: string) => {
    setOutcomeFilter(value);
    setPage(1);
  };

  return {
    actionFilter,
    outcomeFilter,
    onActionChange,
    onOutcomeChange,
    page,
    setPage,
    items,
    total,
    error,
    loading,
  };
}
