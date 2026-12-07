import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { DemoScenarioResponse } from "../api/types";
import { useLiveAnnouncer } from "../context/LiveAnnouncerContext";
import { getErrorMessage } from "../utils/errors";

export interface BannerMessage {
  kind: "error" | "success" | "info";
  msg: string;
}

export function useDemoScenario() {
  const { announce } = useLiveAnnouncer();
  const [data, setData] = useState<DemoScenarioResponse | null>(null);
  const [banner, setBanner] = useState<BannerMessage | null>(null);
  const [busy, setBusy] = useState(false);

  const loadDemo = useCallback(async () => {
    try {
      const res = await api.getDemoScenario();
      setData(res);
    } catch (err) {
      setBanner({ kind: "error", msg: getErrorMessage(err, "Failed to load Demo Scenario.") });
    }
  }, []);

  useEffect(() => {
    let active = true;
    api
      .getDemoScenario()
      .then((res) => {
        if (active) setData(res);
      })
      .catch((err: unknown) => {
        if (active) {
          setBanner({ kind: "error", msg: getErrorMessage(err, "Failed to load Demo Scenario.") });
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const runAction = async (work: () => Promise<string>, fallbackError: string) => {
    setBusy(true);
    try {
      const msg = await work();
      setBanner({ kind: "success", msg });
      announce(msg);
    } catch (err) {
      setBanner({ kind: "error", msg: getErrorMessage(err, fallbackError) });
    } finally {
      setBusy(false);
    }
  };

  const handleGenerate = () =>
    runAction(async () => {
      const res = await api.generateTransfers("demo");
      await loadDemo();
      return `Generated ${res.created_count} demo transfer proposals (${res.skipped_duplicates} already active).`;
    }, "Failed to generate demo proposals.");

  const handleApprove = (id: number) =>
    runAction(async () => {
      await api.approveTransfer(id, "Approved in Demo Scenario walkthrough");
      await loadDemo();
      return `Approved Demo transfer #${id}.`;
    }, "Approval failed.");

  const handleComplete = (id: number) =>
    runAction(async () => {
      await api.completeTransfer(id, "Simulated delivery completed in Demo walkthrough");
      await loadDemo();
      return `Completed simulated Demo transfer #${id}.`;
    }, "Completion failed.");

  const handleReset = () =>
    runAction(async () => {
      const res = await api.resetDemoScenario();
      setData(res);
      return "Demo scenario reset to canonical A/B/C initial inventory (X: 5/100/20, Y: 80/10/15, Z: 20/15/120).";
    }, "Reset failed.");

  return {
    data,
    banner,
    busy,
    handleGenerate,
    handleApprove,
    handleComplete,
    handleReset,
  };
}
