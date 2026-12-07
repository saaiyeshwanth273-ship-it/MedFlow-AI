import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { api, ApiError, registerUnauthorizedHandler, setCsrfToken } from "../api/client";
import { ErrorBoundary } from "../components/ErrorBoundary";
import { AuthProvider } from "../context/AuthContext";
import { LiveAnnouncerProvider } from "../context/LiveAnnouncerContext";
import {
  MANAGER_ME,
  OFFICER_ME,
  SAMPLE_PROC_PROPOSAL,
  SAMPLE_PROC_REC,
  SAMPLE_PROPOSAL,
  VIEWER_ME,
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

function Bomb({ shouldThrow }: { shouldThrow: boolean }) {
  if (shouldThrow) {
    throw new Error("Simulated render crash");
  }
  return <p>Recovered view content</p>;
}

function BoundaryHarness() {
  const [boom, setBoom] = useState(true);
  return (
    <ErrorBoundary onReset={() => setBoom(false)}>
      <Bomb shouldThrow={boom} />
    </ErrorBoundary>
  );
}

describe("Frontend robustness: ErrorBoundary, 401 session-expired, DecisionDialog, and UI RBAC", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    setCsrfToken(null);
    registerUnauthorizedHandler(null);
  });

  it("ErrorBoundary renders an accessible alert fallback without raw stack text and recovers on retry", async () => {
    const errSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    const user = userEvent.setup();
    const { container } = render(<BoundaryHarness />);

    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: /Something went wrong/i })).toBeInTheDocument();
    expect(screen.queryByText(/Simulated render crash/i)).not.toBeInTheDocument();
    await assertNoAxeViolations(container);

    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByText("Recovered view content")).toBeInTheDocument();
    errSpy.mockRestore();
  });

  it("redirects to /login with an announced session-expired message on 401 and no raw backend text", async () => {
    const fetchMock = vi.fn<typeof fetch>();
    vi.stubGlobal("fetch", fetchMock);

    // Initial /api/v1/auth/me succeeds; subsequent /api/v1/insights returns 401 with raw detail
    fetchMock.mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/api/v1/auth/me")) {
        return Promise.resolve(new Response(JSON.stringify(OFFICER_ME), { status: 200 }));
      }
      return Promise.resolve(
        new Response(JSON.stringify({ code: "AUTH_ERROR", message: "RAW_JWT_EXPIRED_INTERNAL" }), {
          status: 401,
        }),
      );
    });

    const { container } = renderApp("/insights");

    expect(await screen.findByRole("heading", { level: 1, name: /Sign in/i })).toBeInTheDocument();
    expect(
      screen.getAllByText(/Your session has expired\. Please sign in again\./i).length,
    ).toBeGreaterThanOrEqual(1);
    expect(screen.queryByText(/RAW_JWT_EXPIRED_INTERNAL/i)).not.toBeInTheDocument();
    await assertNoAxeViolations(container);
    vi.unstubAllGlobals();
  });

  it("Redistribution DecisionDialog traps focus, restores focus on Escape, approves/rejects, and announces", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "me").mockResolvedValue(OFFICER_ME);
    vi.spyOn(api, "getTransferProposals").mockResolvedValue({
      items: [SAMPLE_PROPOSAL, { ...SAMPLE_PROPOSAL, id: 102, status: "APPROVED" }],
      total: 2,
      page: 1,
      page_size: 20,
    });
    vi.spyOn(api, "approveTransfer").mockResolvedValue({ ...SAMPLE_PROPOSAL, status: "APPROVED" });
    vi.spyOn(api, "rejectTransfer").mockResolvedValue({ ...SAMPLE_PROPOSAL, status: "REJECTED" });
    vi.spyOn(api, "completeTransfer").mockResolvedValue({ ...SAMPLE_PROPOSAL, id: 102, status: "COMPLETED" });
    vi.spyOn(api, "generateTransfers").mockResolvedValue({
      created_count: 1,
      skipped_duplicates: 0,
      expired_swept: 0,
      proposals: [SAMPLE_PROPOSAL],
    });

    const { container } = renderApp("/redistribution");
    const approveTrigger = await screen.findByRole("button", { name: /^Approve$/i });

    // 1. Open Approve dialog -> Escape closes & restores focus to the triggering button
    await user.click(approveTrigger);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await user.tab();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(approveTrigger).toHaveFocus();

    // 2. Re-open Approve, confirm -> live-region announces approval
    await user.click(approveTrigger);
    await user.type(screen.getByLabelText(/Decision note/i), "Verified route");
    await user.click(screen.getByRole("button", { name: /Confirm approve/i }));
    await waitFor(() => expect(api.approveTransfer).toHaveBeenCalledWith(101, "Verified route"));
    expect(screen.getAllByText(/Transfer proposal #101 marked APPROVE\./i).length).toBeGreaterThanOrEqual(1);

    // 3. Open Reject, verify <3 char validation blocks submit, then submit valid reason
    await user.click(screen.getByRole("button", { name: /^Reject$/i }));
    await user.type(screen.getByLabelText(/Decision note/i), "no");
    await user.click(screen.getByRole("button", { name: /Confirm reject/i }));
    expect(screen.getByText(/at least 3 characters/i)).toBeInTheDocument();
    await user.clear(screen.getByLabelText(/Decision note/i));
    await user.type(screen.getByLabelText(/Decision note/i), "Stock needed locally");
    await user.click(screen.getByRole("button", { name: /Confirm reject/i }));
    await waitFor(() => expect(api.rejectTransfer).toHaveBeenCalledWith(101, "Stock needed locally"));

    // 4. Toggle Evidence, Mark Completed, Generate, and filter status
    const evidenceBtns = screen.getAllByRole("button", { name: /^Evidence$/i });
    expect(evidenceBtns.length).toBeGreaterThan(0);
    await user.click(evidenceBtns[0] as HTMLElement);
    expect(screen.getByRole("button", { name: /Hide evidence/i })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Mark Completed/i }));
    await user.click(screen.getByRole("button", { name: /Confirm complete/i }));
    await waitFor(() => expect(api.completeTransfer).toHaveBeenCalledWith(102, ""));
    await user.click(screen.getByRole("button", { name: /Generate Optimizer Proposals/i }));
    await waitFor(() => expect(api.generateTransfers).toHaveBeenCalledWith("main"));
    await user.selectOptions(screen.getByLabelText(/Proposal status/i), "APPROVED");
    await assertNoAxeViolations(container);
  });

  it("enforces UI RBAC: viewer sees no approve/reject/generate/draft controls on Redistribution & Procurement", async () => {
    vi.spyOn(api, "me").mockResolvedValue(VIEWER_ME);
    vi.spyOn(api, "getTransferProposals").mockResolvedValue({
      items: [SAMPLE_PROPOSAL],
      total: 1,
      page: 1,
      page_size: 20,
    });
    vi.spyOn(api, "getProcurementRecommendations").mockResolvedValue({
      items: [SAMPLE_PROC_REC],
      total: 1,
      page: 1,
      page_size: 20,
    });
    vi.spyOn(api, "getProcurementProposals").mockResolvedValue({
      items: [SAMPLE_PROC_PROPOSAL],
      total: 1,
      page: 1,
      page_size: 25,
    });

    const r1 = renderApp("/redistribution");
    await screen.findByText(/DEMO-B-X-01/);
    expect(screen.queryByRole("button", { name: /^Approve$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Reject$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Generate Optimizer Proposals/i })).not.toBeInTheDocument();
    await assertNoAxeViolations(r1.container);
    r1.unmount();

    const r2 = renderApp("/procurement");
    expect((await screen.findAllByText(/Medicine X/)).length).toBeGreaterThanOrEqual(1);
    expect(screen.queryByRole("button", { name: /^Approve$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Reject$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Draft Proposal/i })).not.toBeInTheDocument();
    await assertNoAxeViolations(r2.container);
  });

  it("enforces UI RBAC: facility_manager sees Generate/Draft (scoped to own facility) but no Approve/Reject", async () => {
    vi.spyOn(api, "me").mockResolvedValue(MANAGER_ME);
    vi.spyOn(api, "getTransferProposals").mockResolvedValue({
      items: [SAMPLE_PROPOSAL],
      total: 1,
      page: 1,
      page_size: 20,
    });
    vi.spyOn(api, "getProcurementRecommendations").mockResolvedValue({
      items: [SAMPLE_PROC_REC, { ...SAMPLE_PROC_REC, facility_id: 9, facility_name: "Other PHC" }],
      total: 2,
      page: 1,
      page_size: 20,
    });
    vi.spyOn(api, "getProcurementProposals").mockResolvedValue({
      items: [SAMPLE_PROC_PROPOSAL],
      total: 1,
      page: 1,
      page_size: 25,
    });

    const r1 = renderApp("/redistribution");
    await screen.findByText(/DEMO-B-X-01/);
    expect(screen.getByRole("button", { name: /Generate Optimizer Proposals/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Approve$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Reject$/i })).not.toBeInTheDocument();
    r1.unmount();

    const r2 = renderApp("/procurement");
    const draftButtons = await screen.findAllByRole("button", { name: /Draft Proposal/i });
    expect(draftButtons).toHaveLength(2);
    expect(draftButtons[0]).toBeEnabled();
    expect(draftButtons[1]).toBeDisabled();
    expect(screen.queryByRole("button", { name: /^Approve$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Reject$/i })).not.toBeInTheDocument();
    await assertNoAxeViolations(r2.container);
  });

  it("handles Redistribution API errors cleanly with accessible alert banners", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "me").mockResolvedValue(OFFICER_ME);
    vi.spyOn(api, "getTransferProposals").mockRejectedValueOnce(new ApiError(500, "ERR", "Queue unavailable"));
    vi.spyOn(api, "generateTransfers").mockRejectedValueOnce(new Error("network down"));

    const { container } = renderApp("/redistribution");
    expect(await screen.findByText(/Queue unavailable/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Generate Optimizer Proposals/i }));
    expect(await screen.findByText(/Failed to generate proposals/i)).toBeInTheDocument();
    await assertNoAxeViolations(container);
  });
});
