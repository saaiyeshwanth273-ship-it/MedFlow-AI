import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { AccessibleDialog } from "../components/AccessibleDialog";
import { ProjectionChart } from "../components/ProjectionChart";
import { RiskBadge } from "../components/RiskBadge";
import { SAMPLE_PROJECTION } from "./fixtures";
import { assertNoAxeViolations } from "./setup";

function DialogHarness() {
  const [open, setOpen] = useState(false);
  return (
    <div>
      <button type="button" onClick={() => setOpen(true)}>
        Open Dialog
      </button>
      <AccessibleDialog open={open} title="Confirm Transfer" onClose={() => setOpen(false)}>
        <button type="button" onClick={() => setOpen(false)}>
          Cancel
        </button>
        <button type="button">Confirm</button>
      </AccessibleDialog>
    </div>
  );
}

describe("Shared accessible UI components", () => {
  it("RiskBadge renders icon + text for every risk tier including UNKNOWN", () => {
    render(
      <div>
        <RiskBadge level="CRITICAL" />
        <RiskBadge level="HIGH" />
        <RiskBadge level="MEDIUM" />
        <RiskBadge level="LOW" />
        <RiskBadge level="UNKNOWN" />
      </div>,
    );
    expect(screen.getByText("Critical")).toBeInTheDocument();
    expect(screen.getByText("High")).toBeInTheDocument();
    expect(screen.getByText("Medium")).toBeInTheDocument();
    expect(screen.getByText("Low")).toBeInTheDocument();
    expect(screen.getByText("Unknown")).toBeInTheDocument();
  });

  it("AccessibleDialog traps focus, closes on Escape, and restores focus to trigger", async () => {
    const user = userEvent.setup();
    render(<DialogHarness />);

    const trigger = screen.getByRole("button", { name: "Open Dialog" });
    await user.click(trigger);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cancel" })).toHaveFocus();

    await user.tab();
    expect(screen.getByRole("button", { name: "Confirm" })).toHaveFocus();

    // Tab wraps back to first focusable inside modal (focus trap)
    await user.tab();
    expect(screen.getByRole("button", { name: "Cancel" })).toHaveFocus();

    // Escape closes modal and restores focus to trigger
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });

  it("ProjectionChart includes accessible SVG, plain text summary, data table, and passes axe", async () => {
    const user = userEvent.setup();
    const { container } = render(<ProjectionChart data={SAMPLE_PROJECTION} />);
    expect(screen.getByRole("img")).toBeInTheDocument();
    expect(screen.getAllByText(/60-day unified horizon/i).length).toBeGreaterThanOrEqual(1);
    await user.click(screen.getByRole("button", { name: /Show projection data table/i }));
    expect(screen.getByRole("table")).toBeInTheDocument();
    await assertNoAxeViolations(container);
  });
});
