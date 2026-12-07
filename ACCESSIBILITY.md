# ACCESSIBILITY.md — MedFlow AI WCAG 2.2 AA Accessibility Verification

## 1. Honest Verification Methodology (Automated / Agent-Driven vs. Human)

Automated accessibility tools detect only a subset of WCAG 2.2 AA defects (commonly estimated at 30–57%), and `jsdom` cannot compute rendered CSS contrast, media-query behavior, or layout reflow. MedFlow AI therefore separates **automated and agent-driven browser verification** from **human testing that has NOT been performed**:

### Automated & Agent-Driven Verification Layers (Executed)
1. **Static Design-Token Contrast Audit (`scripts/check_contrast.py`)**: Parses `frontend/src/styles/tokens.css` and computes WCAG 2.2 relative luminance ratios across **24** foreground/background and non-text UI pairs, including focus-ring contrast on every light and dark surface where focus appears.
2. **Component & View DOM Semantics Audit (`vitest` + `axe-core` in `frontend/src/test/views.a11y.test.tsx`, `robustness.test.tsx`, `pages.coverage.test.tsx`, `components.test.tsx`)**: Runs `axe-core` across all 9 views (Login, Dashboard, Stockout Risk, Expiry, Redistribution, Procurement, AI Decision Intelligence, Demo Scenario, Audit Log), `ErrorBoundary`, 401 session-expired login notice, UI RBAC views, and empty/error states (`26/26` tests passed, `0` violations).
3. **Real Chromium Rendered Audit (`@axe-core/playwright` via `scripts/tasks.py e2e` / `frontend/src/test/e2e/a11y.spec.ts`)**: Drives real headless Chromium against the live single-origin FastAPI server serving the production `frontend/dist` bundle, verifying:
   - `axe-core` WCAG 2.0/2.1/2.2 A & AA rules (including rendered `color-contrast`) across Login, all 8 authenticated routes, the SVG forecast chart + data table, and the decision modal (`0` violations).
   - First-Tab skip link activation and computed focus-ring visibility & contrast (`>= 3.0:1`) on dark header/navigation links.
   - `emulateMedia({ reducedMotion: "reduce" })` collapsing CSS transitions/animations (`<= 0.01 ms`).
   - `emulateMedia({ forcedColors: "active" })` maintaining visible borders and focus outlines on buttons/badges/header links.
   - `200%` zoom equivalent (`640x400`) and `400%` zoom equivalent (`320x640`, WCAG 1.4.10 Reflow) with zero horizontal page overflow.
   - Zero CSP violations and zero console errors.
4. **Agent-Driven Interactive Browser Walkthrough**: Conducted by an automated browser subagent navigating all 9 views at `1280x800` to inspect visual layout, table fit, focus states, modal dismissal, and non-color-only risk indicators.

### Human Verification (NOT Performed)
- **No human assistive-technology testing** was conducted with live screen readers (NVDA, JAWS, VoiceOver, TalkBack), speech-input software, or switch devices.
- **No native OS High Contrast / Forced Colors session** was manually inspected by a human reviewer (only Chromium's `emulateMedia({ forcedColors: "active" })` emulation was tested).
- **No human cognitive, magnification, or keyboard-only ergonomic usability study** was conducted.

---

## 2. WCAG 2.2 AA Design Token Contrast Matrix (`scripts/check_contrast.py`)

During hardening, auditing focus-ring contrast across dark surfaces uncovered a real WCAG 1.4.11 failure: `--color-focus-ring` (`#1d4ed8`) against `--color-nav-bg` (`#0f2942`) measured only `~2.0:1`. We added `--color-focus-ring-inverse` (`#fde047`) for dark header, navigation, and brand surfaces, bringing all **24/24** pairs well above WCAG 2.2 AA thresholds (`4.5:1` text, `3.0:1` non-text UI & focus indicators):

| Pair Purpose | Foreground | Background | Measured Ratio | Threshold | Status |
| --- | --- | --- | ---: | ---: | --- |
| Primary body text on page | `#111827` | `#f4f6f8` | `16.37:1` | `4.5:1` | PASS |
| Primary text on card surface | `#111827` | `#ffffff` | `17.74:1` | `4.5:1` | PASS |
| Secondary text on page | `#374151` | `#f4f6f8` | `9.51:1` | `4.5:1` | PASS |
| Secondary text on card surface | `#374151` | `#ffffff` | `10.31:1` | `4.5:1` | PASS |
| Primary button text on brand | `#ffffff` | `#0b5394` | `7.84:1` | `4.5:1` | PASS |
| Primary button hover text | `#ffffff` | `#073763` | `12.10:1` | `4.5:1` | PASS |
| Navigation link text on header | `#ffffff` | `#0f2942` | `14.83:1` | `4.5:1` | PASS |
| Hyperlink text on card surface | `#0b5394` | `#ffffff` | `7.84:1` | `4.5:1` | PASS |
| `CRITICAL` risk badge | `#7f1d1d` | `#fee2e2` | `8.20:1` | `4.5:1` | PASS |
| `HIGH` risk badge | `#7c2d12` | `#ffedd5` | `8.18:1` | `4.5:1` | PASS |
| `MEDIUM` risk badge | `#713f12` | `#fef9c3` | `8.07:1` | `4.5:1` | PASS |
| `LOW` risk badge | `#14532d` | `#dcfce7` | `8.30:1` | `4.5:1` | PASS |
| `UNKNOWN` risk badge | `#334155` | `#e2e8f0` | `8.40:1` | `4.5:1` | PASS |
| Error alert text/bg | `#7f1d1d` | `#fef2f2` | `9.16:1` | `4.5:1` | PASS |
| Success alert text/bg | `#14532d` | `#f0fdf4` | `8.70:1` | `4.5:1` | PASS |
| Focus ring on card / dialog / input surface (1.4.11) | `#1d4ed8` | `#ffffff` | `6.70:1` | `3.0:1` | PASS |
| Focus ring on page background (1.4.11) | `#1d4ed8` | `#f4f6f8` | `6.19:1` | `3.0:1` | PASS |
| Focus ring on subtle / table-header surface (1.4.11) | `#1d4ed8` | `#edf1f5` | `5.90:1` | `3.0:1` | PASS |
| Inverse focus ring on dark header & nav (1.4.11) | `#fde047` | `#0f2942` | `11.25:1` | `3.0:1` | PASS |
| Inverse focus ring on skip link & active nav brand (1.4.11) | `#fde047` | `#0b5394` | `5.95:1` | `3.0:1` | PASS |
| Inverse focus ring on dark brand hover surface (1.4.11) | `#fde047` | `#073763` | `9.18:1` | `3.0:1` | PASS |
| Input border on surface (1.4.11) | `#64748b` | `#ffffff` | `4.76:1` | `3.0:1` | PASS |
| Chart demand line (1.4.11) | `#0b5394` | `#ffffff` | `7.84:1` | `3.0:1` | PASS |
| Chart FEFO stock line (1.4.11) | `#047857` | `#ffffff` | `5.48:1` | `3.0:1` | PASS |

---

## 3. Implemented Inclusive Design Controls

- **Semantic landmarks & heading hierarchy**: Every authenticated view renders `<header>`, `<nav aria-label="Primary navigation">`, `<main id="main-content" tabIndex={-1}>`, and `<footer>`, with exactly one `<h1>` per page and sequential `<h2>`/`<h3>` levels (`Layout.tsx`, all 9 pages). Unique `<title>` updates per route via `useDocumentTitle.ts`.
- **Skip link & surface-aware visible focus indicators**: First focusable element is `<a className="skip-link" href="#main-content">Skip to main content</a>`; `:focus-visible` renders a `3px solid #1d4ed8` ring on light surfaces (`>= 5.90:1`) and `3px solid #fde047` on dark header/nav/brand surfaces (`>= 5.95:1`, up to `11.25:1`).
- **Accessible modal dialogs (`AccessibleDialog.tsx`, `useFocusTrap.ts`)**: Uses `role="dialog"`, `aria-modal="true"`, `aria-labelledby`, traps `Tab`/`Shift+Tab` inside the modal, closes on `Escape`, and restores focus to the triggering control on close.
- **Non-color-only status encoding (`RiskBadge.tsx`)**: Every risk level combines a distinct geometric symbol (`▲` Critical, `◆` High, `●` Medium, `✓` Low, `?` Unknown), text label, high-contrast border, and tinted background (WCAG 1.4.1).
- **Accessible data visualizations (`ProjectionChart.tsx`)**: The hand-built SVG forecast & FEFO depletion chart provides `role="img"`, `<title>`, `<desc>`, a plain-English text summary paragraph above the graphic, distinct solid + dashed strokes, and a keyboard-operable `"Show projection data table"` button revealing a semantic `<table>` with `<caption>` and `<th scope="col">`.
- **Accessible forms, tables & live feedback**: All inputs have explicit `<label htmlFor>`, `aria-invalid`, and `aria-describedby` error messaging; all tables include `<caption>`, `<th scope="col">`, and `aria-sort` on sortable columns; `LiveAnnouncerContext.tsx` announces async mutations via `aria-live="polite"`.
- **Reflow, reduced motion & forced colors (`global.css`)**: Supports `200%` (`640px`) and `400%` (`320px`) reflow with zero horizontal page overflow (wide tables scroll inside `.table-scroll` containers), collapses animation/transition duration under `@media (prefers-reduced-motion: reduce)`, and enforces explicit `CanvasText` / `Highlight` outlines and borders under `@media (forced-colors: active)`.

---

## 4. Verification Checklist (Observed Results & Attribution)

| Check | Verification Type | Tool / Test | Observed Result |
| --- | --- | --- | --- |
| Static WCAG 2.2 AA contrast (text, UI & all 6 focus-ring surfaces) | Automated | `scripts/check_contrast.py` | **PASS** — 24/24 pairs (`4.76:1` to `17.74:1`) |
| All 9 views + ErrorBoundary + 401 + RBAC + empty/error states (`axe-core` jsdom) | Automated | `npm run test:coverage` (`26` Vitest tests) | **PASS** — `26/26` tests, 0 axe violations |
| Real Chromium rendered `axe-core` (Login + 8 views + chart + table + modal) | Automated (real browser) | `scripts/tasks.py e2e` (`a11y.spec.ts`) | **PASS** — `1/1` (`25.0 s`), 0 violations (including `color-contrast`), 0 CSP/console errors |
| Skip link first Tab stop & dark header focus-ring computed contrast | Automated (real browser) | `scripts/tasks.py e2e` (`a11y.spec.ts`) | **PASS** — Skip link focused on Tab; header link ring contrast `>= 3.0:1` |
| `prefers-reduced-motion: reduce` media emulation | Automated (real browser) | `scripts/tasks.py e2e` (`a11y.spec.ts`) | **PASS** — Transition/animation durations `<= 0.01 ms` |
| `forced-colors: active` media emulation | Automated (real browser) | `scripts/tasks.py e2e` (`a11y.spec.ts`) | **PASS** — Visible borders & focus outlines preserved |
| `200%` (`640px`) & `400%` (`320px`) viewport reflow | Automated (real browser) | `scripts/tasks.py e2e` (`a11y.spec.ts`) | **PASS** — `scrollWidth - clientWidth <= 2px` at both widths |
| Modal focus trap & Escape focus restoration | Automated (unit + real browser) | `components.test.tsx` + `a11y.spec.ts` | **PASS** — Dialog closes on Escape and restores trigger focus |
| Static JSX a11y lint | Automated | `eslint src` (`eslint-plugin-jsx-a11y`) | **PASS** — 0 warnings, 0 errors |
| Visual/keyboard walkthrough across all 9 views | Agent-driven browser session | Automated browser subagent (`1280x800`) | **PASS** — Layout, focus outlines, badges, modals verified |
| Live NVDA / JAWS / VoiceOver human screen-reader audit | **Human** | *(Not performed)* | **NOT TESTED** — Requires human assistive-technology reviewer |
| Native OS Windows High Contrast / macOS Increase Contrast audit | **Human** | *(Not performed)* | **NOT TESTED** — Only Chromium `forced-colors` emulation verified |
