import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { FacilityItem, ScenarioKey } from "../api/types";

export function useFacilities(scenario: ScenarioKey = "main"): FacilityItem[] {
  const [facilities, setFacilities] = useState<FacilityItem[]>([]);

  useEffect(() => {
    api
      .getFacilities(scenario)
      .then((res) => setFacilities(res.items))
      .catch(() => {});
  }, [scenario]);

  return facilities;
}
