import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { DashboardResponse } from "../api/types";
import { getErrorMessage } from "../utils/errors";

export function useDashboard() {
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api
      .getDashboard("main")
      .then((res) => {
        if (active) setData(res);
      })
      .catch((err: unknown) => {
        if (active) setError(getErrorMessage(err, "Failed to load dashboard."));
      });
    return () => {
      active = false;
    };
  }, []);

  return { data, error };
}
