# ACCESSIBILITY.md — MedFlow AI WCAG 2.2 AA Accessibility Verification

## 1. Honest Verification Methodology (Automated + Manual)

Automated accessibility checks catch roughly 30–57% of WCAG 2.2 AA defects, and `jsdom` cannot evaluate rendered CSS color contrast or layout reflow. MedFlow AI therefore combines **four complementary verification layers**:

1. **Static Design-Token Contrast Audit (`scripts/check_contrast.py`)**: Parses `frontend/src/styles/tokens.css` and computes WCAG 2.2 relative luminance ratios across all 19 foreground/background and non-text UI contrast pairs.
2. **Component & View DOM Semantics Audit (`vitest` + `axe-core` in `frontend/src/test/views.a11y.test.tsx`)**: Runs `axe-core` across all 9 views (Login, Dashboard, Stockout Risk, Expiry, Redistribution, Procurement, AI Decision Intelligence, Demo Scenario, Audit Log) and interactive states (`0` violations).
3. **Real Chromium Rendered Audit (`@axe-core/playwright` in `frontend/src/test/e2e/a11y.spec.ts`)**: Drives real headless Chromium against the live single-origin FastAPI server serving the production `frontend/dist` bundle, auditing rendered WCAG 2.0/2.1/2.2 A & AA rules (including real computed `color-contrast`), interactive SVG chart + data table, modal focus/Escape handling, 320 px WCAG 1.4.10 reflow, and zero CSP/console errors (`1 passed`, `0` violations).
4. **Manual Keyboard & Visual Browser Walkthrough**: Executed interactively across all 9 views at `1280x800` viewport, verifying focus visibility, Tab flow, modal dismissal, non-color-only status indicators, and legibility.

---

## 2. WCAG 2.2 AA Design Token Contrast Matrix (`scripts/check_contrast.py`)

All **19/19** foreground/background and non-text UI token pairs pass WCAG 2.2 AA (minimum `4.5:1` for normal text, `3.0:1` for UI components, focus rings, and graphical objects under WCAG 1.4.11):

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
| Focus indicator ring (1.4.11) | `#1d4ed8` | `#ffffff` | `6.70:1` | `3.0:1` | PASS |
| Input border on surface (1.4.11) | `#64748b` | `#ffffff` | `4.76:1` | `3.0:1` | PASS |
| Chart demand line (1.4.11) | `#0b5394` | `#ffffff` | `7.84:1` | `3.0:1` | PASS |
| Chart FEFO stock line (1.4.11) | `#047857` | `#ffffff` | `5.48:1` | `3.0:1` | PASS |

---

## 3. Implemented Inclusive Design Controls

- **Semantic landmarks & heading hierarchy**: Every authenticated view renders `<header>`, `<nav aria-label="Primary navigation">`, `<main id="main-content" tabIndex={-1}>`, and `<footer>`, with exactly one `<h1>` per page and sequential `<h2>`/`<h3>` levels (`Layout.tsx`, all 9 pages). Unique `<title>` updates per route via `useDocumentTitle.ts`.
- **Skip link & visible focus indicators**: First focusable element is `<a className="skip-link" href="#main-content">Skip to main content</a>`; global `:focus-visible` renders a `3px solid #1d4ed8` ring with `2px` offset (`6.70:1` contrast).
- **Accessible modal dialogs (`AccessibleDialog.tsx`, `useFocusTrap.ts`)**: Uses `role="dialog"`, `aria-modal="true"`, `aria-labelledby`, traps `Tab`/`Shift+Tab` inside the modal, closes on `Escape`, and restores focus to the triggering control on close.
- **Non-color-only status encoding (`RiskBadge.tsx`)**: Every risk level combines a distinct geometric symbol (`▲` Critical, `◆` High, `●` Medium, `✓` Low, `?` Unknown), text label, high-contrast border, and tinted background — never relying on color alone (WCAG 1.4.1).
- **Accessible data visualizations (`ProjectionChart.tsx`)**: The hand-built SVG forecast & FEFO depletion chart provides `role="img"`, `<title>`, `<desc>`, a plain-English text summary paragraph above the graphic, high-contrast solid + dashed lines (distinguishable without color), and a keyboard-operable `"Show projection data table"` button revealing a semantic `<table>` with `<caption>` and `<th scope="col">`.
- **Accessible forms, tables & live feedback**: All inputs have explicit `<label htmlFor>`, `aria-invalid`, and `aria-describedby` error messaging; all tables include `<caption>`, `<th scope="col">`, and `aria-sort` on sortable columns; `LiveAnnouncerContext.tsx` announces async mutations (`approve`, `reject`, `complete`, `generate`, `reset`) via `aria-live="polite"`.
- **Reflow & reduced motion (`global.css`)**: Supports `320px` viewport reflow (WCAG 1.4.10) with zero horizontal page overflow (wide tables scroll inside `.table-scroll` containers) and honors `@media (prefers-reduced-motion: reduce)`.

---

## 4. Verification Checklist (Observed Results)

| Check | Method | Observed Result |
| --- | --- | --- |
| Static WCAG 2.2 AA contrast on all tokens | `python3 scripts/check_contrast.py` | **PASS** — 19/19 pairs (`4.76:1` to `17.74:1`) |
| All 9 views DOM semantics (`axe-core` jsdom) | `npm run test:coverage` (`views.a11y.test.tsx`) | **PASS** — 9/9 views, 0 violations |
| Real Chromium rendered `axe-core` (Login + 8 views + chart + table + modal) | `npx playwright test` (`a11y.spec.ts`) | **PASS** — 11/11 rendered axe scans, 0 violations (including `color-contrast`), 0 CSP/console errors |
| Skip link first Tab stop | Playwright `a11y.spec.ts` | **PASS** — Tab focuses `"Skip to main content"` |
| Modal focus trap & Escape restoration | `components.test.tsx` + Playwright `a11y.spec.ts` | **PASS** — Dialog closes on Escape and returns focus |
| Interactive keyboard focus indicator | Live browser walkthrough | **PASS** — High-contrast blue focus outline observed on Tab traversal |
| 320 px viewport reflow (WCAG 1.4.10) | Playwright `a11y.spec.ts` | **PASS** — `documentElement.scrollWidth - clientWidth <= 2px` |
| Static JSX a11y lint | `eslint src` (`eslint-plugin-jsx-a11y`) | **PASS** — 0 warnings, 0 errors |

---

## 5. Honest Accessibility Limitations

- **Assistive-technology screen reader testing**: Live human listening sessions with NVDA, JAWS, or VoiceOver were not performed in this automated environment. ARIA roles, labels, landmarks, live regions, and table semantics were verified via `axe-core` in real Chromium and React Testing Library accessibility-role queries (`getByRole`, `getByLabelText`).
- **Windows High Contrast / Forced Colors**: System-level `forced-colors` mode in Windows was not manually toggled during the headless run, though badges and buttons retain explicit `1px solid currentColor` borders so outlines remain visible under forced colors.
