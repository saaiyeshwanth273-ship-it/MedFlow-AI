import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const USERNAME = process.env.MEDFLOW_E2E_USER ?? "officer_1";
const PASSWORD = process.env.MEDFLOW_E2E_PASSWORD ?? "";
const WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

function parseRgb(rgb: string): [number, number, number] {
  const m = rgb.match(/\d+/g);
  if (!m || m.length < 3) return [0, 0, 0];
  return [Number(m[0]), Number(m[1]), Number(m[2])];
}

function relativeLuminance([r, g, b]: [number, number, number]): number {
  const chan = (v: number) => {
    const s = v / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * chan(r) + 0.7152 * chan(g) + 0.0722 * chan(b);
}

function contrastRatio(rgb1: string, rgb2: string): number {
  const l1 = relativeLuminance(parseRgb(rgb1));
  const l2 = relativeLuminance(parseRgb(rgb2));
  const [hi, lo] = l1 >= l2 ? [l1, l2] : [l2, l1];
  return (hi + 0.05) / (lo + 0.05);
}

test.describe("Real Chromium WCAG 2.2 AA, Focus, Media Emulation, Reflow & CSP", () => {
  test("All views, dark-header focus ring, reduced-motion, forced-colors, and 200%/400% zoom pass", async ({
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

    // 1. Verify visible high-contrast focus rings on Skip link, dark header brand, & dark nav links
    await page.goto("/stockout");
    await expect(page.getByRole("heading", { level: 1, name: /Stockout Risk/i })).toBeVisible();
    await page.keyboard.press("Tab");
    await expect(page.getByRole("link", { name: /Skip to main content/i })).toBeFocused();
    await page.keyboard.press("Tab");
    const headerBrand = page.locator(".app-header .brand-title");
    await expect(headerBrand).toBeFocused();
    const headerFocus = await page.evaluate(() => {
      const el = document.activeElement as HTMLElement | null;
      const hdr = document.querySelector(".app-header") as HTMLElement | null;
      if (!el || !hdr) return null;
      const cs = getComputedStyle(el);
      return {
        outlineStyle: cs.outlineStyle,
        outlineWidth: parseFloat(cs.outlineWidth),
        outlineColor: cs.outlineColor,
        bgColor: getComputedStyle(hdr).backgroundColor,
      };
    });
    expect(headerFocus).not.toBeNull();
    expect(headerFocus?.outlineStyle).not.toBe("none");
    expect(headerFocus?.outlineWidth ?? 0).toBeGreaterThanOrEqual(2);
    expect(
      contrastRatio(headerFocus?.outlineColor ?? "", headerFocus?.bgColor ?? ""),
      "Header focus ring contrast must be >= 3.0:1 against dark header",
    ).toBeGreaterThanOrEqual(3.0);

    // Inspect projection chart + accessible data table
    await page.getByRole("button", { name: /Inspect chart/i }).first().click();
    await expect(page.getByRole("img", { name: /Demand confidence band/i })).toBeVisible();
    await page.getByRole("button", { name: /Show projection data table/i }).click();
    const chartAxe = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
    expect(chartAxe.violations, "Axe violations with projection chart + table open").toEqual([]);

    // Verify Redistribution generate + accessible modal + Escape close
    await page.goto("/redistribution");
    await expect(page.getByRole("heading", { level: 1, name: /Smart Redistribution/i })).toBeVisible();
    await page.getByRole("button", { name: /Generate Optimizer Proposals/i }).click();
    await page.waitForLoadState("networkidle");
    await page.getByRole("button", { name: /^Approve$/i }).first().click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();
    const dialogAxe = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
    expect(dialogAxe.violations, "Axe violations with Approve modal open").toEqual([]);
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);

    // 2. prefers-reduced-motion emulation
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1, name: /Dashboard/i })).toBeVisible();
    const transitionMs = await page.evaluate(() => {
      const btn = document.querySelector(".btn") as HTMLElement | null;
      return btn ? parseFloat(getComputedStyle(btn).transitionDuration) * 1000 : 0;
    });
    expect(transitionMs).toBeLessThanOrEqual(1);
    await page.emulateMedia({ reducedMotion: "no-preference" });

    // 3. forced-colors emulation
    await page.emulateMedia({ forcedColors: "active" });
    await expect(page.getByRole("heading", { level: 1, name: /Dashboard/i })).toBeVisible();
    const forcedAxe = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
    expect(forcedAxe.violations, "Axe violations under forced-colors").toEqual([]);
    await page.emulateMedia({ forcedColors: "none" });

    // 4. 200% zoom (640x400 equivalent of 1280x800) & 400% zoom / 320px WCAG 1.4.10 reflow
    for (const vp of [
      { width: 640, height: 400, label: "200% zoom (640px)" },
      { width: 320, height: 640, label: "400% zoom / WCAG 1.4.10 (320px)" },
    ]) {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await page.goto("/");
      await expect(page.getByRole("heading", { level: 1, name: /Dashboard/i })).toBeVisible();
      await page.waitForLoadState("networkidle");
      const overflowPx = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(overflowPx, `No horizontal page overflow at ${vp.label}`).toBeLessThanOrEqual(2);
    }

    expect(cspErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
    expect(postLoginConsoleErrors).toEqual([]);
  });
});
