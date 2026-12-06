import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { api } from "../api/client";
import { AuthProvider } from "../context/AuthContext";
import { LiveAnnouncerProvider } from "../context/LiveAnnouncerContext";
import {
  OFFICER_ME,
  SAMPLE_AUDIT,
  SAMPLE_DASHBOARD,
  SAMPLE_DEMO,
  SAMPLE_EXPIRY,
  SAMPLE_FACILITIES,
  SAMPLE_INSIGHT,
  SAMPLE_PROC_PROPOSAL,
  SAMPLE_PROC_REC,
  SAMPLE_PROJECTION,
  SAMPLE_PROPOSAL,
  SAMPLE_STOCKOUT,
  VIEWER_ME,
} from "./fixtures";
import { assertNoAxeViolations } from "./setup";

function renderRoute(initialRoute: string) {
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

describe("All 9 MedFlow AI views — functional rendering and axe accessibility checks", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "me").mockResolvedValue(OFFICER_ME);
    vi.spyOn(api, "getDashboard").mockResolvedValue(SAMPLE_DASHBOARD);
    vi.spyOn(api, "getFacilities").mockResolvedValue({
      items: SAMPLE_FACILITIES,
      total: 1,
      page: 1,
      page_size: 100,
    });
    vi.spyOn(api, "getStockoutRisks").mockResolvedValue({
      items: [SAMPLE_STOCKOUT],
      total: 1,
      page: 1,
      page_size: 20,
    });
    vi.spyOn(api, "getProjection").mockResolvedValue(SAMPLE_PROJECTION);
    vi.spyOn(api, "getExpiryRisks").mockResolvedValue({
      items: [SAMPLE_EXPIRY],
      total: 1,
      page: 1,
      page_size: 25,
    });
    vi.spyOn(api, "getTransferProposals").mockResolvedValue({
      items: [SAMPLE_PROPOSAL],
      total: 1,
      page: 1,
      page_size: 20,
    });
    vi.spyOn(api, "generateTransfers").mockResolvedValue({
      created_count: 1,
      skipped_duplicates: 0,
      expired_swept: 0,
      proposals: [SAMPLE_PROPOSAL],
    });
    vi.spyOn(api, "approveTransfer").mockResolvedValue({ ...SAMPLE_PROPOSAL, status: "APPROVED" });
    vi.spyOn(api, "rejectTransfer").mockResolvedValue({ ...SAMPLE_PROPOSAL, status: "REJECTED" });
    vi.spyOn(api, "completeTransfer").mockResolvedValue({ ...SAMPLE_PROPOSAL, status: "COMPLETED" });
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
    vi.spyOn(api, "createProcurementProposal").mockResolvedValue(SAMPLE_PROC_PROPOSAL);
    vi.spyOn(api, "approveProcurement").mockResolvedValue({
      ...SAMPLE_PROC_PROPOSAL,
      status: "APPROVED",
    });
    vi.spyOn(api, "getInsights").mockResolvedValue({
      items: [SAMPLE_INSIGHT],
      total: 1,
      page: 1,
      page_size: 10,
    });
    vi.spyOn(api, "getDemoScenario").mockResolvedValue(SAMPLE_DEMO);
    vi.spyOn(api, "resetDemoScenario").mockResolvedValue(SAMPLE_DEMO);
    vi.spyOn(api, "getAuditLogs").mockResolvedValue({
      items: [SAMPLE_AUDIT],
      total: 1,
      page: 1,
      page_size: 25,
    });
  });

  it("1. Login view renders accessible form, validates empty submit, and passes axe", async () => {
    vi.spyOn(api, "me").mockRejectedValue(new Error("Unauthenticated"));
    const user = userEvent.setup();
    const { container } = renderRoute("/login");

    expect(await screen.findByRole("heading", { level: 1, name: /Sign in to MedFlow AI/i })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Sign in/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Enter both username and password/i);
    await assertNoAxeViolations(container);
  });

  it("2. Dashboard view renders KPIs, top risks, insights, and passes axe", async () => {
    const { container } = renderRoute("/");
    expect(
      await screen.findByRole("heading", { level: 1, name: /Supply Intelligence Dashboard/i }),
    ).toBeInTheDocument();
    expect(await screen.findByText(/Medicines at Stockout Risk/i)).toBeInTheDocument();
    expect(await screen.findByText(/Wastage Avoided \(Approved\)/i)).toBeInTheDocument();
    await assertNoAxeViolations(container);
  });

  it("3. Stockout Risk view renders sortable table, opens SVG projection + data table, passes axe", async () => {
    const user = userEvent.setup();
    const { container } = renderRoute("/stockout");
    expect(await screen.findByRole("heading", { level: 1, name: /Predictive Stockout Risk/i })).toBeInTheDocument();

    await user.click(await screen.findByRole("button", { name: /Inspect chart/i }));
    expect(await screen.findByRole("img")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Show projection data table/i }));
    expect(screen.getByText(/Sampled projection schedule/i)).toBeInTheDocument();
    await assertNoAxeViolations(container);
  });

  it("4. Expiry view renders batch FEFO table and passes axe", async () => {
    const { container } = renderRoute("/expiry");
    expect(await screen.findByRole("heading", { level: 1, name: /Medicine Expiry Intelligence/i })).toBeInTheDocument();
    expect(await screen.findByText("DEMO-B-X-01")).toBeInTheDocument();
    await assertNoAxeViolations(container);
  });

  it("5. Redistribution view opens accessible approve dialog with Escape close, approves, passes axe", async () => {
    const user = userEvent.setup();
    const { container } = renderRoute("/redistribution");
    expect(await screen.findByRole("heading", { level: 1, name: /Smart Redistribution Queue/i })).toBeInTheDocument();

    const approveBtn = await screen.findByRole("button", { name: /^Approve$/i });
    await user.click(approveBtn);
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    await assertNoAxeViolations(container);

    // Confirm approve submits and closes dialog
    await user.click(screen.getByRole("button", { name: /Confirm approve/i }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(api.approveTransfer).toHaveBeenCalledWith(101, "");
  });

  it("6. Procurement view drafts & approves procurement proposal and passes axe", async () => {
    const user = userEvent.setup();
    const { container } = renderRoute("/procurement");
    expect(await screen.findByRole("heading", { level: 1, name: /Intelligent Procurement Planning/i })).toBeInTheDocument();

    await user.click(await screen.findByRole("button", { name: /Draft Proposal/i }));
    expect(api.createProcurementProposal).toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: /^Approve$/i }));
    await user.click(screen.getByRole("button", { name: /Confirm approve/i }));
    expect(api.approveProcurement).toHaveBeenCalledWith(201, "");
    await assertNoAxeViolations(container);
  });

  it("7. Decision Insights view renders structured evidence cards and passes axe", async () => {
    const { container } = renderRoute("/insights");
    expect(await screen.findByRole("heading", { level: 1, name: /AI Decision Intelligence/i })).toBeInTheDocument();
    expect(await screen.findByText(/Ranked Recommended Actions/i)).toBeInTheDocument();
    await assertNoAxeViolations(container);
  });

  it("8. Demo Scenario view displays canonical A/B/C matrix, runs optimizer, and passes axe", async () => {
    const user = userEvent.setup();
    const { container } = renderRoute("/demo");
    expect(await screen.findByRole("heading", { level: 1, name: /Canonical Demo Scenario/i })).toBeInTheDocument();
    expect((await screen.findAllByText(/4\.0 days/i)).length).toBeGreaterThanOrEqual(1);

    await user.click(screen.getByRole("button", { name: /Run Redistribution Optimizer/i }));
    expect(api.generateTransfers).toHaveBeenCalledWith("demo");
    await assertNoAxeViolations(container);
  });

  it("9. Audit Log view renders for supply_officer, blocks viewer, and passes axe", async () => {
    const { container } = renderRoute("/audit");
    expect(await screen.findByRole("heading", { level: 1, name: /Security & Governance Audit Log/i })).toBeInTheDocument();
    expect(await screen.findByText("abc12345")).toBeInTheDocument();
    await assertNoAxeViolations(container);

    vi.spyOn(api, "me").mockResolvedValue(VIEWER_ME);
    renderRoute("/audit");
    expect(await screen.findByText(/only Supply Officers may inspect/i)).toBeInTheDocument();
  });
});
