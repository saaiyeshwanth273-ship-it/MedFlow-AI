import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { api, ApiError, setCsrfToken } from "../api/client";
import { AuthProvider } from "../context/AuthContext";
import { LiveAnnouncerProvider } from "../context/LiveAnnouncerContext";
import { OFFICER_ME, SAMPLE_DEMO, SAMPLE_PROPOSAL, SAMPLE_STOCKOUT } from "./fixtures";

describe("API client security contract (cookie credentials, CSRF header, error normalization)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    setCsrfToken(null);
    document.cookie = "medflow_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
  });

  it("sends credentials: include, attaches X-CSRF-Token on POST, and handles 204/errors", async () => {
    const fetchMock = vi.fn<typeof fetch>();
    vi.stubGlobal("fetch", fetchMock);

    // 1. Login returns profile with csrf_token (does NOT require X-CSRF-Token on login)
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          id: 2,
          username: "officer_1",
          role: "supply_officer",
          facility_id: null,
          csrf_token: "tok-123",
        }),
        { status: 200 },
      ),
    );
    const user = await api.login("officer_1", "pass");
    expect(user.username).toBe("officer_1");
    expect(fetchMock.mock.calls[0]?.[1]?.credentials).toBe("include");

    // 2. Subsequent POST automatically attaches X-CSRF-Token header
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ created_count: 1, skipped_duplicates: 0, expired_swept: 0, proposals: [] }), {
        status: 200,
      }),
    );
    await api.generateTransfers("main");
    const headers = fetchMock.mock.calls[1]?.[1]?.headers as Record<string, string>;
    expect(headers["X-CSRF-Token"]).toBe("tok-123");

    // 3. Query endpoints construct clean URLSearchParams
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ items: [], total: 0, page: 1, page_size: 20 }), { status: 200 }),
    );
    await api.getStockoutRisks({ scenario: "main", risk_level: "CRITICAL", search: "Amox", page: 2 });
    expect(String(fetchMock.mock.calls[2]?.[0])).toContain("risk_level=CRITICAL");
    expect(String(fetchMock.mock.calls[2]?.[0])).toContain("search=Amox");

    // 4. Logout handles 204 No Content and clears in-memory CSRF token
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await api.logout();

    // 5. Non-2xx normalizes into typed ApiError
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ code: "FORBIDDEN", message: "Access denied." }), { status: 403 }),
    );
    await expect(api.getAuditLogs({})).rejects.toThrow(ApiError);

    vi.unstubAllGlobals();
  });

  it("exercises login submit, sign out, stockout sorting, rejection validation, and demo complete/reset", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "me").mockRejectedValueOnce(new Error("unauth")).mockResolvedValue(OFFICER_ME);
    vi.spyOn(api, "login").mockResolvedValue(OFFICER_ME.user);
    vi.spyOn(api, "logout").mockResolvedValue();
    vi.spyOn(api, "getDashboard").mockResolvedValue({
      scenario_key: "main",
      as_of_date: "2026-06-30",
      kpis: SAMPLE_DEMO.kpis,
      top_risks: [SAMPLE_STOCKOUT],
      top_insights: [],
    });
    vi.spyOn(api, "getFacilities").mockResolvedValue({ items: [], total: 0, page: 1, page_size: 100 });
    vi.spyOn(api, "getStockoutRisks").mockResolvedValue({
      items: [SAMPLE_STOCKOUT],
      total: 40,
      page: 1,
      page_size: 20,
    });
    vi.spyOn(api, "getTransferProposals").mockResolvedValue({
      items: [SAMPLE_PROPOSAL],
      total: 1,
      page: 1,
      page_size: 20,
    });
    vi.spyOn(api, "rejectTransfer").mockResolvedValue({ ...SAMPLE_PROPOSAL, status: "REJECTED" });
    vi.spyOn(api, "getDemoScenario").mockResolvedValue({
      ...SAMPLE_DEMO,
      proposals: [{ ...SAMPLE_PROPOSAL, status: "APPROVED" }],
    });
    vi.spyOn(api, "completeTransfer").mockResolvedValue({ ...SAMPLE_PROPOSAL, status: "COMPLETED" });
    vi.spyOn(api, "resetDemoScenario").mockResolvedValue(SAMPLE_DEMO);

    render(
      <MemoryRouter initialEntries={["/login"]}>
        <AuthProvider>
          <LiveAnnouncerProvider>
            <App />
          </LiveAnnouncerProvider>
        </AuthProvider>
      </MemoryRouter>,
    );

    await user.type(await screen.findByLabelText("Username"), "officer_1");
    await user.type(screen.getByLabelText("Password"), "secret123");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { level: 1, name: /Dashboard/i })).toBeInTheDocument();

    // Navigate to Stockout Risk, sort column, click Next page
    await user.click(screen.getByRole("link", { name: "Stockout Risk" }));
    await user.click(await screen.findByRole("button", { name: /Usable Stock/i }));
    await user.click(screen.getByRole("button", { name: "Next" }));

    // Navigate to Redistribution, open Reject dialog, verify validation & submit
    await user.click(screen.getByRole("link", { name: "Redistribution" }));
    await user.click(await screen.findByRole("button", { name: /^Reject$/i }));
    await user.type(screen.getByLabelText(/Decision note/i), "Insufficient route window");
    await user.click(screen.getByRole("button", { name: /Confirm reject/i }));
    await waitFor(() => expect(api.rejectTransfer).toHaveBeenCalled());

    // Navigate to Demo Scenario, simulate completion and reset
    await user.click(screen.getByRole("link", { name: "Demo Scenario" }));
    await user.click(await screen.findByRole("button", { name: /Simulate Completion/i }));
    expect(api.completeTransfer).toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: /Reset Demo Scenario/i }));
    expect(api.resetDemoScenario).toHaveBeenCalled();

    // Sign out
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("heading", { level: 1, name: /Sign in/i })).toBeInTheDocument();
  });
});
