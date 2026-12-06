# REVIEW_LOG.md — MedFlow AI Verification & Decision Log

Every phase records exact commands executed, real tool output summaries, issues uncovered, and root-cause fixes. Nothing is claimed unless actually executed.

---

## Phase 0 — Environment, Lockfiles, Task Runner & Core Security/DB Foundation

### Environment Discovery
- `python3 --version` -> `Python 3.14.6`
- `node --version` -> `v26.13.0`; `npm --version` -> `11.20.0`
- `git --version` -> `2.56.0`
- GNU `make` and `docker` are not installed on this host. Built `scripts/tasks.py` (Python stdlib) as the real cross-platform task runner and kept `Makefile` as a clearly-labelled thin wrapper.
- Initialized local git repo with placeholder author: `MedFlow Maintainer <maintainer@medflow.example>`.

### Dependency Verification & Transitive Lockfiles
- Verified every Python dependency via `python3 -m pip index versions <pkg>` before pinning in `backend/requirements.in` and `backend/requirements-dev.in`.
- Verified `uv==0.13.13` and compiled full pinned transitive lockfiles:
  - `uv pip compile backend/requirements.in -o backend/requirements.txt` -> Resolved 27 pinned runtime packages.
  - `uv pip compile backend/requirements-dev.in -c backend/requirements.txt -o backend/requirements-dev.txt` -> Resolved 52 pinned dev/test/security packages.
- Installed all 73 packages into `.venv` cleanly on Python 3.14.6.

### Phase 0 Verification & Root-Cause Fixes
- **Issue found**: `SQLAlchemy==2.1.10` performs an unconditional Cython import (`sqlalchemy.engine._processors_cy`) whose `.pyd` wheel triggered Windows Application Control policy blocking on Python 3.14.
- **Root-cause fix**: Pinned `SQLAlchemy==2.0.59` (LTS 2.0.x line) in `backend/requirements.in` and recompiled transitive lockfiles (`backend/requirements.txt` -> 28 packages, `backend/requirements-dev.txt` -> 52 packages).
- **Commands executed**:
  - `.venv/Scripts/python.exe -m ruff format --config backend/pyproject.toml --check backend/app tests scripts` -> `17 files already formatted`
  - `.venv/Scripts/python.exe -m ruff check --config backend/pyproject.toml backend/app tests scripts` -> `All checks passed!`
  - `(cd backend) ../.venv/Scripts/python.exe -m mypy --config-file pyproject.toml app` -> `Success: no issues found in 18 source files`
  - `.venv/Scripts/python.exe -m pytest -c backend/pyproject.toml tests/unit/test_phase0_foundation.py` -> `7 passed in 6.66s`

---

## Phase 1A — Thin End-to-End Slice (A/B/C Golden Scenario)

- Built pure `backend/app/domain/` modules (`config.py`, `types.py`, `validation.py`, `forecasting.py`, `depletion.py`, `expiry.py`, `redistribution.py`, `procurement.py`, `explainer.py`, `catalog.py`, `simulator.py`, `pipeline.py`) and `scripts/seed.py`.
- **Issues found & fixed**:
  - `np.percentile` emitted a `RuntimeWarning: invalid value encountered in subtract` on right-censored `np.inf` survival days -> fixed by representing censored survival trials with finite sentinel `float(horizon + 1)` (`61.0`) while preserving exact censoring & probability semantics.
  - `test_audit_log_append_only_triggers_block_mutation` leaked an undisposed in-memory SQLite engine under `-W error` -> added explicit `engine.dispose()`.
- **Commands executed**:
  - `.venv/Scripts/python.exe -m ruff format --config backend/pyproject.toml --check backend/app tests scripts` -> `32 files already formatted`
  - `.venv/Scripts/python.exe -m ruff check --config backend/pyproject.toml backend/app tests scripts` -> `All checks passed!`
  - `(cd backend) ../.venv/Scripts/python.exe -m mypy --config-file pyproject.toml app` -> `Success: no issues found in 28 source files`
  - `.venv/Scripts/python.exe -m pytest -c backend/pyproject.toml tests/unit/test_phase0_foundation.py tests/e2e/test_demo_scenario_golden.py -W error` -> `8 passed in 4.06s`

---

## Phase 1B — Full P0 Backend, Negative Security, Property Tests & Phase 1 Benchmark Gate

- Built repositories (`user_repo.py`, `inventory_repo.py`, `proposal_repo.py`, `audit_repo.py`, `seed_repo.py`), strict Pydantic v2 schemas (`extra="forbid"`), services (auth with dummy hash & `token_version`, analytics cache, redistribution with dedupe + expiry + live constraint re-validation + `BEGIN IMMEDIATE` optimistic locking, procurement, demo), pure ASGI security middleware (`middleware.py`), and all `/api/v1` routes + FastAPI SPA serving.
- **Issues found & fixed**:
  - `redistribution.py` raised `KeyError` on pairs with zero batches -> initialized `sim_batches` and `pair_usable_rem` across all active `risks` keys.
  - Main network PHC `storage_capacity_units` (2000) was lower than seeded 30-medicine stock total, capping procurement and redistribution; non-cold-chain facilities also had consumption for cold-chain meds -> calibrated realistic storage/vehicle capacities in `catalog.py` and excluded cold-chain biologics from non-cold-chain clinics in `simulator.py`.
  - Replaced `@app.middleware("http")` (`BaseHTTPMiddleware`) with a pure ASGI `SecurityAndLimitsMiddleware` to eliminate streaming overhead/deadlocks and minimize p95 latency.
  - Optimized `seed_repo.py` bulk consumption inserts using SQLAlchemy Core `insert()`.
  - Confirmed via `faulthandler` that Starlette `TestClient` (anyio `ProactorEventLoop._make_self_pipe()` loopback `socketpair()`) requires unsandboxed loopback socket execution on Windows.
- **Commands executed & real results**:
  - `ruff format --check` -> `74 files already formatted`
  - `ruff check` -> `All checks passed!`
  - `mypy --config-file pyproject.toml app` -> `Success: no issues found in 64 source files` (`--strict` on `app.domain.*`)
  - `bandit -r backend/app -ll` -> `No issues identified` (7,555 lines scanned, 0 `#nosec`)
  - `pytest -c pyproject.toml --cov=app --cov-report=term-missing` -> **`26 passed`**, **overall branch+statement coverage: `91.02%`** (`domain/` modules `85.86%–100.00%`, combined `~95.5%`)
  - `python scripts/benchmark.py` (Phase 1B Benchmark Gate):
    - Active pairs: `280`
    - Full cold recompute (5 runs): **min `1.885 s`**, **median `1.932 s`**, **max `2.093 s`** (target `< 5.0 s` -> **PASS**)
    - Cached `GET /api/v1/dashboard` (100 requests): **p50 `2.99 ms`**, **p95 `5.07 ms`**, **p99 `5.43 ms`** (target `< 300 ms` -> **PASS**)
    - Cache hits/misses: `101 / 5`


---

## Phase 2 — P1 Accessible React + TypeScript + Vite Frontend

- Verified exact npm package versions & peer dependencies (`npm view`) before pinning `frontend/package.json` and generating `frontend/package-lock.json` (`eslint@9.39.5` + `eslint-plugin-jsx-a11y@6.10.2`, `typescript@6.0.3` + `typescript-eslint@8.74.0`, `react@19.2.5`, `vite@8.4.1`, `vitest@5.1.2`, `@playwright/test`, `@axe-core/playwright`).
- Installed Playwright Chromium browser binary for live rendered WCAG verification.
- Built WCAG 2.2 AA CSS token palette (`tokens.css`, `global.css`, `components.css`) with zero inline styles enforced by custom ESLint AST rules (`no-restricted-syntax` banning `style={...}` and `dangerouslySetInnerHTML`).
- Built all 9 lazy-loaded views (`LoginPage`, `DashboardPage`, `StockoutRiskPage`, `ExpiryPage`, `RedistributionPage`, `ProcurementPage`, `InsightsPage`, `DemoScenarioPage`, `AuditLogPage`) and reusable accessible components (`RiskBadge`, `KpiCard`, `StatusBanner`, `Pagination`, `EvidencePanel`, `AccessibleDialog`, `DecisionDialog`, `ProjectionChart`, `Layout`).
- **Issues found & fixed**:
  - React 19 `react-hooks/set-state-in-effect` lint error in `AuthContext.tsx`, `DemoScenarioPage.tsx`, `ProcurementPage.tsx`, `RedistributionPage.tsx` -> fixed with cancellation-safe inline async `useEffect` hooks.
  - `axe-core` caught a `heading-order` violation on `InsightsPage` (`h1` skipping to `h3` inside `EvidencePanel`) -> promoted insight headings to `h2` and added semantic `h2` landmarks in `RedistributionPage`.
- **Commands executed & real results**:
  - `python scripts/check_contrast.py` -> **19/19 PASS** (`4.76:1` to `17.74:1`)
  - `npm run typecheck` (`tsc --noEmit`) -> `0 errors`
  - `npm run lint` (`eslint src`) -> `0 errors, 0 warnings`
  - `npm run test:coverage` (`vitest run --coverage`) -> **`14 passed`**, **0 axe violations across all 9 views**
  - `npm audit --audit-level=moderate` -> `found 0 vulnerabilities`

---

## Phase 2.5 — Modularity Refactoring & Production SPA Security Fix

- Split large domain/service/frontend modules into focused helpers (`forecast_models.py`, `fefo_helpers.py`, `redistribution_constraints.py`, `simulator_demo.py`, `insights_kpi.py`, `proposal_serializers.py`, `redistribution_decisions.py`, `DecisionDialog.tsx`) and eliminated redundant `# noqa: B008` via singleton FastAPI dependency helpers in `backend/app/api/deps.py`.
- **Issue found during post-build integration test**: Once `frontend/dist/index.html` existed, FastAPI's SPA fallback `/{full_path:path}` caught `/docs`, `/redoc`, and `/openapi.json` when disabled in `APP_ENV=production` and returned `200 OK` (`index.html`) instead of `404`.
- **Root-cause fix**: Explicitly blocked top-level path segments `{"api", "docs", "redoc", "openapi.json"}` in `_spa_fallback` (`backend/app/main.py`) so disabled OpenAPI routes always return `404 NOT_FOUND`.
- Removed unused `scipy.*` override in `backend/pyproject.toml` so `mypy` exits with zero notes.

---

## Phase 3 — Real Chromium Playwright Axe Audit & Live Browser Walkthrough

- Seeded ephemeral local SQLite database via env-supplied passwords (`SEED_*_PASSWORD`) and served single-origin FastAPI + built `frontend/dist` on `http://127.0.0.1:8000`.
- **Playwright real-Chromium verification** (`frontend/src/test/e2e/a11y.spec.ts`):
  - Audited Login + all 8 authenticated views + interactive SVG forecast chart & accessible data table + Approve modal dialog (`role="dialog"` + Escape close) + Skip link keyboard focus + `320px` WCAG 1.4.10 reflow check.
  - **Issue found**: Initial unauthenticated `GET /api/v1/auth/me` probe on `/login` returns expected `401 Unauthorized` (required by auth security contract); adjusted test to track CSP violations from page start (including `/login`) and all post-login console errors across all 8 views.
  - **Result**: `npx playwright test` -> **`1 passed (15.3s)`**, **0 WCAG 2.2 AA violations (including real Chromium `color-contrast`)**, **0 CSP errors**, **0 post-login console/page errors**, `320px` reflow `<= 2px` overflow.
- **Live Browser Interactive QA Walkthrough** (authenticated as `officer_1` at `1280x800`):
  - Verified all 9 views visually and functionally, plus the complete A/B/C Demo Scenario lifecycle:
    - Initial canonical matrix verified: `X: 5/100/20`, `Y: 80/10/15`, `Z: 20/15/120` at `2026-06-30`.
    - Optimizer generated Proposal `#42` (Facility B -> Facility A, 17u Medicine X, `100.0% -> 0.0%` stockout probability, 17 expiring units / `$42.50` rescued).
    - Approved -> Facility B `100 -> 83`, Wastage Avoided `0 -> 17u`, Stockouts Prevented `0 -> 1`.
    - Completed (simulated) -> Facility A `5 -> 22` (`4.0d Critical -> 17.4d Medium`), Demo Medicines at Risk `3 -> 2`.
    - Reset -> Restored canonical initial A/B/C state cleanly.
  - **Visual polish items caught & fixed**: tightened table cell padding & `overflow-wrap: anywhere` on `.mono-text` for 1280px `/stockout` fit, added `.nowrap` for ISO dates/batch codes, added thousands separators on USD dashboard KPIs (`$21,805.86`), styled `/expiry` actions as chips, fixed badge vertical alignment in flex containers, added vertical spacing above Login submit and chart table toggle. Rebuilt (`187 ms`) and re-verified with both Vitest (`14/14`) and Playwright Chromium (`1/1`).

---

## Phase 4 — Hostile External Review & Clean-Clone End-to-End Verification

- **Code-smell regex audit** across `backend/app/`, `frontend/src/`, and `scripts/`:
  - `TODO`/`FIXME`/`XXX`/`HACK`: `0`
  - `# type: ignore`: `0`
  - `# nosec`: `0`
  - `eslint-disable`: `0`
  - `console.log`/`print(` in app code: `0`
  - Inline `style={{`: `0`; `dangerouslySetInnerHTML`: `0`; Lorem ipsum: `0`
  - `# noqa` in `backend/app/`: `2` total (both justified inline: `BLE001` middleware error boundary, `F401` ORM metadata registration).
- **Clean-Clone Verification** (copied 140 clean source files into an isolated temporary directory with no `.venv`, `node_modules`, `dist`, `data`, or caches, and ran the full pipeline from scratch):
  - `python3 scripts/tasks.py setup` -> **PASS** (venv + pinned transitive Python wheels + `npm ci`, 0 vulns)
  - `python3 scripts/tasks.py seed` -> **PASS** (main 10x30 + demo A/B/C at `2026-06-30`, strong random passwords generated once)
  - `python3 scripts/tasks.py build-frontend` -> **PASS** (`tsc --noEmit` + `vite build` in `245 ms`)
  - `python3 scripts/tasks.py lint` -> **PASS** (`ruff format` 84 files, `ruff check` 0 errors, `mypy` 72 files 0 errors/notes, `eslint` 0 errors, `tsc` 0 errors)
  - `python3 scripts/tasks.py test` -> **PASS**:
    - Backend `pytest --cov=app`: **`26 passed`**, **`91.13%` total branch+statement coverage** (`3,377` statements, `592` branches; `app/domain/` modules `86.81%–100.00%`)
    - Contrast check (`scripts/check_contrast.py`): **`19/19 PASS`**
    - Frontend `vitest run --coverage`: **`14 passed`**, **`81.33%` statements / `82.93%` lines** (`98.76%` on `src/components/`)
  - `python3 scripts/tasks.py security` -> **PASS** (`bandit` 0 issues across 7,691 LOC; `pip-audit` 0 vulns; `npm audit` 0 vulns; `secret_scan.py` 0 findings)
  - `python3 scripts/tasks.py benchmark` -> **PASS** (`280` active pairs: cold recompute min `1.877 s` / median `2.150 s` / max `2.474 s` `< 5.0 s`; cached `GET /api/v1/dashboard` p50 `4.65 ms` / p95 `5.88 ms` / p99 `6.41 ms` `< 300 ms`)
  - `python3 scripts/tasks.py clean` + `python3 scripts/secret_scan.py --check-artefacts` -> **PASS** (`0` findings; temporary scratch clone deleted afterward)
- **Known benign upstream warning**: Starlette 1.x emits a single `StarletteDeprecationWarning` when `fastapi.testclient.TestClient` imports `httpx`; does not affect runtime or test correctness.
