import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const USERNAME = process.env.MEDFLOW_E2E_USER ?? "officer_1";
const PASSWORD = process.env.MEDFLOW_E2E_PASSWORD ?? "";
const WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

test.describe("Real Chromium WCAG 2.2 AA, Reflow, Keyboard & CSP verification", () => {
  test("Login, all 8 authenticated views, interactive modal/chart, and 320px reflow pass Playwright axe with zero console/CSP errors", async ({
    page,
  }) => {
    const cspErrors: string[] = [];
    const postLoginConsoleErrors: string[] = [];
    const pageErrors: string[] = [];
    let loggedIn = false;
    page.on("console", (msg) => {
      if (msg.type() === "error") {
        if (msg.text().toLowerCase().includes("content security policy")) {
          cspErrors.push(msg.text());
        } else if (loggedIn) {
          postLoginConsoleErrors.push(msg.text());
        }
      }
    });
    page.on("pageerror", (err) => {
      pageErrors.push(String(err));
    });

    await page.goto("/login");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const loginAxe = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
    expect(loginAxe.violations).toEqual([]);

    if (!PASSWORD) {
      test.skip(true, "Set MEDFLOW_E2E_PASSWORD to test authenticated live views.");
      return;
    }

    await page.getByLabel("Username").fill(USERNAME);
    await page.getByLabel("Password").fill(PASSWORD);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByRole("heading", { level: 1, name: /Dashboard/i })).toBeVisible();
    loggedIn = true;
    await page.waitForLoadState("networkidle");

    const routes: Array<{ path: string; heading: RegExp }> = [
      { path: "/", heading: /Dashboard/i },
      { path: "/stockout", heading: /Stockout Risk/i },
      { path: "/expiry", heading: /Expiry Intelligence/i },
      { path: "/redistribution", heading: /Smart Redistribution/i },
      { path: "/procurement", heading: /Procurement Planning/i },
      { path: "/insights", heading: /AI Decision Intelligence/i },
      { path: "/demo", heading: /Canonical Demo Scenario/i },
      { path: "/audit", heading: /Audit Log/i },
    ];

    for (const { path, heading } of routes) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
      await expect(page.locator("[aria-busy='true']")).toHaveCount(0);
      await page.waitForLoadState("networkidle");
      const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
      expect(results.violations, `Axe violations on ${path}`).toEqual([]);
    }

    // Verify keyboard skip link & Stockout projection chart + accessible data table
    await page.goto("/stockout");
    await expect(page.getByRole("heading", { level: 1, name: /Stockout Risk/i })).toBeVisible();
    await page.keyboard.press("Tab");
    await expect(page.getByRole("link", { name: /Skip to main content/i })).toBeFocused();
    const inspectBtn = page.getByRole("button", { name: /Inspect chart/i }).first();
    await expect(inspectBtn).toBeVisible();
    await inspectBtn.click();
    await expect(page.getByRole("img", { name: /Demand confidence band/i })).toBeVisible();
    await page.getByRole("button", { name: /Show projection data table/i }).click();
    const chartAxe = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
    expect(chartAxe.violations, "Axe violations with projection chart + table open").toEqual([]);

    // Verify Redistribution generate + accessible decision dialog + Escape close
    await page.goto("/redistribution");
    await expect(page.getByRole("heading", { level: 1, name: /Smart Redistribution/i })).toBeVisible();
    await page.getByRole("button", { name: /Generate Optimizer Proposals/i }).click();
    await page.waitForLoadState("networkidle");
    const approveBtn = page.getByRole("button", { name: /^Approve$/i }).first();
    await expect(approveBtn).toBeVisible();
    await approveBtn.click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();
    const dialogAxe = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
    expect(dialogAxe.violations, "Axe violations with Approve modal open").toEqual([]);
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);

    // Verify WCAG 1.4.10 Reflow at 320px viewport (no horizontal page overflow)
    await page.setViewportSize({ width: 320, height: 640 });
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1, name: /Dashboard/i })).toBeVisible();
    await page.waitForLoadState("networkidle");
    const overflowPx = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth
    );
    expect(overflowPx, "Page should not horizontally overflow at 320px viewport").toBeLessThanOrEqual(2);

    expect(cspErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
    expect(postLoginConsoleErrors).toEqual([]);
  });
});
