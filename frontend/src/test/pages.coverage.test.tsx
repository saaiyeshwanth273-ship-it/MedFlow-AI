import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { api, ApiError, registerUnauthorizedHandler, setCsrfToken } from "../api/client";
import { AuthProvider } from "../context/AuthContext";
import { LiveAnnouncerProvider } from "../context/LiveAnnouncerContext";
import { formatProbPct, formatUsd } from "../utils/format";
import {
  OFFICER_ME,
  SAMPLE_EXPIRY,
  SAMPLE_FACILITIES,
  SAMPLE_INSIGHT,
  SAMPLE_PROC_PROPOSAL,
  SAMPLE_PROC_REC,
  SAMPLE_STOCKOUT,
} from "./fixtures";
import { assertNoAxeViolations } from "./setup";

function renderApp(initialRoute: string) {
  return render(
    <MemoryRouter initialEntries={[initialRoute]}>
      <AuthProvider>
        <LiveAnnouncerProvider>
          <App />
        </LiveAnnouncerProvider>
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("API client methods, error normalization, and format utilities", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    setCsrfToken(null);
    registerUnauthorizedHandler(null);
    document.cookie = "medflow_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
  });

  it("exercises every API wrapper, document.cookie CSRF reading, and non-JSON/401 error mapping", async () => {
    document.cookie = "medflow_csrf=cookie-tok-99; path=/";
    const fetchMock = vi.fn<typeof fetch>().mockImplementation(() =>
      Promise.resolve(new Response(JSON.stringify({ items: [], total: 0, page: 1, page_size: 20 }), { status: 200 })),
    );
    vi.stubGlobal("fetch", fetchMock);

    await api.getDashboard("main");
    await api.getFacilities("main");
    await api.getProjection(1, 2, "demo");
    await api.getExpiryRisks({ scenario: "main", facility_id: 1, action: "REDISTRIBUTE", only_at_risk: true });
    await api.getTransferProposals({ scenario: "main", status: "PROPOSED" });
    await api.approveTransfer(1, "ok");
    await api.rejectTransfer(1, "no stock");
    await api.completeTransfer(1, "delivered");
    await api.getProcurementRecommendations({ scenario: "main" });
    await api.getProcurementProposals({ scenario: "main", status: "PROPOSED" });
    await api.createProcurementProposal({ scenario: "main", facility_id: 1, medicine_id: 1 });
    await api.approveProcurement(1, "ok");
    await api.rejectProcurement(1, "defer");
    await api.getInsights({ scenario: "main", risk_level: "CRITICAL" });
    await api.getDemoScenario();
    await api.resetDemoScenario();
    await api.getAuditLogs({});

    // POST calls picked up CSRF from document.cookie
    const approveCall = fetchMock.mock.calls.find(([url]) => String(url).includes("/approve"));
    expect((approveCall?.[1]?.headers as Record<string, string>)["X-CSRF-Token"]).toBe("cookie-tok-99");

    // Non-JSON HTML error body maps cleanly to fallback ApiError
    fetchMock.mockResolvedValueOnce(new Response("<html>502 Bad Gateway</html>", { status: 502 }));
    await expect(api.getDashboard("main")).rejects.toMatchObject({
      status: 502,
      code: "API_ERROR",
      message: "Request failed.",
    });

    // 401 on protected path invokes unauthorized handler; 401 on /login does NOT
    const onUnauth = vi.fn();
    registerUnauthorizedHandler(onUnauth);
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ message: "bad creds" }), { status: 401 }));
    await expect(api.login("u", "p")).rejects.toMatchObject({ status: 401, message: "bad creds" });
    expect(onUnauth).not.toHaveBeenCalled();

    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ message: "expired" }), { status: 401 }));
    await expect(api.getDashboard("main")).rejects.toMatchObject({ status: 401, code: "SESSION_EXPIRED" });
    expect(onUnauth).toHaveBeenCalledTimes(1);

    vi.unstubAllGlobals();
  });

  it("formats probabilities with finite-sample bounds and USD with grouping", () => {
    expect(formatProbPct(null)).toBe("Unknown");
    expect(formatProbPct(0.0)).toBe("<1%");
    expect(formatProbPct(0.005)).toBe("<1%");
    expect(formatProbPct(0.996)).toBe(">99%");
    expect(formatProbPct(0.542)).toBe("54.2%");
    expect(formatUsd(1234.5)).toBe("$1,234.50");
  });
});

describe("Empty, error, and filter coverage across Stockout, Expiry, Insights, Audit, Dashboard, Procurement", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "me").mockResolvedValue(OFFICER_ME);
    vi.spyOn(api, "getFacilities").mockResolvedValue({
      items: SAMPLE_FACILITIES,
      total: 1,
      page: 1,
      page_size: 100,
    });
  });

  it("StockoutRiskPage handles filters, empty state, and projection/load errors with 0 axe violations", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "getStockoutRisks")
      .mockResolvedValueOnce({ items: [], total: 0, page: 1, page_size: 20 })
      .mockResolvedValueOnce({
        items: [{ ...SAMPLE_STOCKOUT, censored_p90: true, data_quality_flags: ["MISSING_DAYS_IMPUTED"] }],
        total: 1,
        page: 1,
        page_size: 20,
      })
      .mockRejectedValueOnce(new ApiError(500, "ERR", "Stockout backend unavailable"));
    vi.spyOn(api, "getProjection").mockRejectedValueOnce(new Error("proj fail"));

    const { container } = renderApp("/stockout");
    expect(await screen.findByText(/No stockout risk records match the current filters/i)).toBeInTheDocument();
    await assertNoAxeViolations(container);

    await user.selectOptions(screen.getByLabelText("Facility"), "1");
    expect(await screen.findByText(/MISSING_DAYS_IMPUTED/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Inspect chart/i }));
    expect(await screen.findByText(/Failed to load projection/i)).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Risk level"), "CRITICAL");
    expect(await screen.findByText(/Stockout backend unavailable/i)).toBeInTheDocument();
    await assertNoAxeViolations(container);
  });

  it("ExpiryPage handles empty state, filters, expired badge, and error state with 0 axe violations", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "getExpiryRisks")
      .mockResolvedValueOnce({ items: [], total: 0, page: 1, page_size: 25 })
      .mockResolvedValueOnce({
        items: [{ ...SAMPLE_EXPIRY, days_to_expiry: 0, recommended_action: "FLAG_FOR_DISPOSAL" }],
        total: 1,
        page: 1,
        page_size: 25,
      })
      .mockRejectedValueOnce(new Error("expiry fail"));

    const { container } = renderApp("/expiry");
    expect(await screen.findByText(/No expiry batches match the current filters/i)).toBeInTheDocument();
    await assertNoAxeViolations(container);

    await user.selectOptions(screen.getByLabelText("Facility"), "1");
    expect(await screen.findByText("Expired")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Recommended action"), "REDISTRIBUTE");
    await user.click(screen.getByLabelText(/Show only batches with units at expiry risk/i));
    expect(await screen.findByText(/Failed to load expiry data/i)).toBeInTheDocument();
    await assertNoAxeViolations(container);
  });

  it("InsightsPage handles empty state, risk tier filter, and error state with 0 axe violations", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "getInsights")
      .mockResolvedValueOnce({ items: [], total: 0, page: 1, page_size: 10 })
      .mockResolvedValueOnce({ items: [SAMPLE_INSIGHT], total: 1, page: 1, page_size: 10 })
      .mockRejectedValueOnce(new Error("insights fail"));

    const { container } = renderApp("/insights");
    expect(await screen.findByText(/No decision insights match the selected risk tier/i)).toBeInTheDocument();
    await assertNoAxeViolations(container);

    await user.selectOptions(screen.getByLabelText(/Filter by risk tier/i), "CRITICAL");
    expect(await screen.findByText(/Priority score:/i)).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText(/Filter by risk tier/i), "HIGH");
    expect(await screen.findByText(/Failed to load insights/i)).toBeInTheDocument();
    await assertNoAxeViolations(container);
  });

  it("AuditLogPage, DashboardPage, and ProcurementPage render empty, error, and reject states cleanly", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "getAuditLogs")
      .mockResolvedValueOnce({ items: [], total: 0, page: 1, page_size: 25 })
      .mockRejectedValueOnce(new Error("audit down"));
    const a1 = renderApp("/audit");
    expect(await screen.findByText(/No audit log entries match the current filters/i)).toBeInTheDocument();
    await assertNoAxeViolations(a1.container);
    await user.selectOptions(screen.getByLabelText("Action"), "LOGIN");
    await user.selectOptions(screen.getByLabelText("Outcome"), "DENIED");
    expect(await screen.findByText(/Failed to load audit log/i)).toBeInTheDocument();
    a1.unmount();

    vi.spyOn(api, "getDashboard").mockRejectedValueOnce(new Error("dash down"));
    const d1 = renderApp("/");
    expect(await screen.findByText(/Failed to load dashboard/i)).toBeInTheDocument();
    await assertNoAxeViolations(d1.container);
    d1.unmount();

    vi.spyOn(api, "getProcurementRecommendations").mockResolvedValue({
      items: [SAMPLE_PROC_REC],
      total: 1,
      page: 1,
      page_size: 20,
    });
    vi.spyOn(api, "getProcurementProposals").mockResolvedValue({
      items: [SAMPLE_PROC_PROPOSAL, { ...SAMPLE_PROC_PROPOSAL, id: 202, status: "APPROVED", decision_note: "Done" }],
      total: 2,
      page: 1,
      page_size: 25,
    });
    vi.spyOn(api, "rejectProcurement").mockResolvedValue({ ...SAMPLE_PROC_PROPOSAL, status: "REJECTED" });
    const p1 = renderApp("/procurement");
    await user.click(await screen.findByRole("button", { name: /^Reject$/i }));
    await user.click(screen.getByRole("button", { name: /Confirm reject/i }));
    expect(screen.getByText(/at least 3 characters/i)).toBeInTheDocument();
    await user.type(screen.getByLabelText(/Decision note/i), "Covered by transfer");
    await user.click(screen.getByRole("button", { name: /Confirm reject/i }));
    await waitFor(() => expect(api.rejectProcurement).toHaveBeenCalledWith(201, "Covered by transfer"));
    await assertNoAxeViolations(p1.container);
  });
});
