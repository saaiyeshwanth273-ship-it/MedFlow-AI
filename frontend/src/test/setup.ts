import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import axe from "axe-core";
import { afterEach, expect } from "vitest";

afterEach(() => {
  cleanup();
});

export async function assertNoAxeViolations(container: HTMLElement): Promise<void> {
  // jsdom cannot compute visual contrast; visual contrast is verified separately by
  // scripts/check_contrast.py and Playwright @axe-core/playwright in real Chromium.
  const results = await axe.run(container, {
    rules: {
      "color-contrast": { enabled: false },
      region: { enabled: false },
    },
  });
  const seriousOrCritical = results.violations.filter(
    (v) => v.impact === "serious" || v.impact === "critical",
  );
  expect(seriousOrCritical).toEqual([]);
  expect(results.violations).toEqual([]);
}
