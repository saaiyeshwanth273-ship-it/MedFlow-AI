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


---

## Phase 5 — Surgical Hardening, Portability, Packaging & Privacy Verification

### 1. Install Portability & Multi-Runtime Verification
- Recompiled universal Python `3.11+` lockfiles via `uv pip compile --universal --no-python-downloads --python-preference only-system --python-version 3.11` with portable `--custom-compile-command` headers (`backend/requirements.txt`: 30 pinned packages with Python `< 3.12` / `>= 3.12` `numpy` & `scipy` markers; `backend/requirements-dev.txt`: 53 pinned packages).
- Verified `frontend/package.json` `"engines": { "node": "^22.22.2 || ^24.15.0 || >=26.0.0" }` (`vitest@5.1.2` and `jsdom@31.0.1` reject Node 20).
- Tested full `pytest` suite (`74 passed`, `0` warnings) on **Python 3.14.6** (`48.74 s`) AND on a fresh **Python 3.13.14** venv installed directly from the universal lockfiles (`48.20 s`, `PY313_PYTEST=0`).
- Tested `uv` Python `3.11` & `3.12` fetch on Windows host: Windows Application Control (`os error 4551`) blocked executing unsigned `uv`-managed standalone CPython executables (cleaned up immediately); WSL is not installed (`wsl -l -v` exited `1`); only Node `26.13.0` (`npm 11.20.0`) is installed locally. All untested environments are disclosed explicitly in `README.md` and `FINAL_REVIEW.md`.
- Updated `scripts/tasks.py` to use `sys.executable`, added `tasks.py e2e` (`1 passed`, `22.4 s`, exit `0`) and `tasks.py package`, and added the Playwright `e2e` job to `.github/workflows/ci.yml` (disclosed as not run remotely on GitHub Actions).

### 2. Accessibility Hardening (Focus-Ring Contrast, Media Emulation & Zoom)
- Audited focus-ring contrast on every surface; caught dark-header WCAG 1.4.11 defect (`#1d4ed8` on `#0f2942` `~2.0:1`), fixed with `--color-focus-ring-inverse: #fde047` (`11.25:1` on `#0f2942`, `5.95:1` on `#0b5394`).
- `scripts/check_contrast.py` -> **24/24 PASS** (`4.76:1` to `17.74:1`, including all 6 focus-ring surface pairs).
- `scripts/tasks.py e2e` (`frontend/src/test/e2e/a11y.spec.ts`) -> **`1 passed (22.4 s)`**: verified 0 `axe-core` violations across all views, dark-header computed focus-ring contrast `>= 3.0:1`, `prefers-reduced-motion: reduce`, `forced-colors: active`, `200%` (`640px`) and `400%` (`320px`) reflow (`<= 2px` overflow), and 0 CSP/console errors.
- Updated `ACCESSIBILITY.md` separating automated/agent-driven checks from human assistive-technology checks (not performed).

### 3. Code Quality Refactoring (Before / After Counts)
- **Application source files `> 300` lines**: **6 -> 0** (`backend/app/`: 77 files, max `explainer.py` 300; `frontend/src/`: 43 files, max `types.ts` 294). Split `redistribution.py`, `redistribution_decisions.py`, `RedistributionPage.tsx`, `ProcurementPage.tsx`, `components.css`, and `fixtures.ts` into cohesive modules. (`scripts/tasks.py` 363 and two test suites 326/409 remain single-module files above 300.)
- **Python `backend/app/` functions `> 40` lines**:
  - Body lines (`body[0]` to end): **41 -> 0**; `ruff check --extend-select PLR0915,C901 backend/app` -> **0 errors**.
  - Total physical lines (including multi-line typed signatures & dataclass constructors): **41 -> 18** (max 53 lines).
- **TypeScript pure logic functions (`src/**/*.ts`) `> 40` lines**: **1 -> 0** (`useFocusTrap.ts` refactored); 21 `.tsx` React render components exceed 40 lines due to declarative JSX markup.
- `scripts/tasks.py lint` -> **PASS** (`ruff format` 92 files, `ruff check` 0 errors, `mypy --strict` 77 files 0 errors, `eslint` 0 errors, `tsc` 0 errors).

### 4. Testing, Coverage, Security & Doc-Drift Verification
- Filtered the single known upstream Starlette 1.x `TestClient` deprecation warning in `backend/pyproject.toml` with inline justification and enabled `filterwarnings = ["error", ...]`.
- Fixed root cause of GC `ResourceWarning: unclosed database` in `test_concurrent_double_approval_race_allows_only_one` (isolated worker app lifecycles + `engine.dispose()` in `finally`).
- Added unit tests for every `validation.py` rejection guard & `procurement.py` cap (`tests/unit/test_domain_validation_and_procurement.py`): raised `validation.py` (`85.86% -> 100%`) and `procurement.py` (`89.41% -> 100%`).
- **Measured backend coverage**: **`74 passed`**, **0 warnings**, **`93.90%` total** branch+statement coverage; **`app/domain/` (20 files) `98.73%` aggregate** (`1426/1437` stmts, `289/300` branches), lowest module `backend/app/domain/redistribution.py` at **`90.62%`** (every domain module `>= 90%`).
- Split monolithic integration suite into focused one-behavior-per-test modules (`test_api_lifecycle_and_constraints.py`, `test_security_controls.py`), adding tests for `SameSite=Strict` cookies, production HSTS + empty single-origin CORS, exact `.env.example` `JWT_SECRET_KEY` rejection, per-process random dev secret, and per-username global failed-login cap (`15`).
- Extended `tests/e2e/test_demo_scenario_golden.py` to assert Medicine X (`B->A`), Medicine Y (`A->B`), and Medicine Z (`C->B`) transfers and verify `"100.0%"` / `"0.0%"` certainty claims do not appear (`simulator_demo.py` seeded variance + `<1%` / `>99%` formatting).
- Added `tests/integration/test_openapi_doc_drift.py`, caught real path drift in `TRACEABILITY.md`, synchronized all 25 `/api/v1` endpoints across `TRACEABILITY.md` and `README.md`, and verified `1 passed`.
- Frontend `vitest run --coverage`: **`14/14 passed`**, **`81.81%` statements / `83.68%` lines** (`96.03%` on `src/components/`), `vite build` `152 ms`.
- Security scans: `bandit` (`0`), `pip-audit` (`0` CVEs), `npm audit` (`0` vulnerabilities).

### 5. Real `git clone`, `tasks.py package`, & Privacy Verification
- **Real `git clone` end-to-end verification** (cloned committed `HEAD` into an isolated temporary folder outside the workspace):
  - `py -3 scripts/tasks.py setup` -> **EXIT=0**
  - `py -3 scripts/tasks.py seed` -> **EXIT=0**
  - `py -3 scripts/tasks.py build-frontend` -> **EXIT=0**
  - `py -3 scripts/tasks.py lint` -> **EXIT=0**
  - `py -3 scripts/tasks.py test` -> **EXIT=0** (`74/74` backend, `24/24` contrast, `14/14` frontend)
  - `py -3 scripts/tasks.py e2e` -> **EXIT=0** (`1 passed`, `22.8 s`)
  - `py -3 scripts/tasks.py security` -> **EXIT=0** (`bandit` 0, `pip-audit` 0, `npm audit` 0, `secret_scan.py` 0)
  - Temporary clone directory deleted after verification.
- **`git archive` Packaging & Privacy Audit** (`scripts/tasks.py package` + count-only privacy check):
  - Archive entries packaged from `HEAD`: `189` tracked files; `.git` present in archive: `False`.
  - `.local-privacy-denylist.txt` present in workspace root: `False` (user-created file not yet present at run time); additionally ran `scripts/secret_scan.py --check-artefacts` against extracted archive, lockfile headers, `.git/config`, and `git log --format=%an|%ae|%cn|%ce` with an ephemeral derived local-identity denylist (`4` terms, deleted immediately afterward):
    - Archive file / secret / artefact / privacy hits: `0`
    - Lockfile header privacy hits: `0`
    - `.git/config` privacy hits: `0`
    - Commits scanned: `2` (finalized to `3` after logging this entry); non-placeholder commits: `0`
    - Git metadata findings: `0`


---

## Phase 6 — Polish, Consistency, Multi-Runtime Matrix & Final Re-Measurement

### 1. Code-Quality Debt Resolution (Task 3)
- **Functions `> 40` physical lines in `backend/app/`**: Refactored all **18 -> 0** long functions (signature through end) and added AST guard `scripts/check_function_length.py` wired into `scripts/tasks.py lint`, `tests/unit/test_tasks_preflight.py`, and `.github/workflows/ci.yml`:
  - `scripts/check_function_length.py` -> `Checked 77 files in backend/app (limit <= 40 physical lines): 0 violation(s).`
  - Application source files `> 300` lines: `0` across all `77` `backend/app/` files and all `46` `frontend/src/` files.
- **Pragmas & `# type: ignore` / `# noqa: E402` removal**:
  - Removed all `7` `# type: ignore` from `tests/unit/test_domain_fefo_expiry_procurement_explainer.py` and `tests/property/test_redistribution_properties.py` -> **`0` `# type: ignore`** across `backend/app/`, `tests/`, and `scripts/`.
  - Removed `sys.path` hacks & all `# noqa: E402` from `scripts/seed.py` and `scripts/benchmark.py` (invoked cleanly via `PYTHONPATH=backend python -m scripts.seed` / `scripts.benchmark`) -> **`0` `# noqa: E402`** across the repo; `4` justified `# noqa` remain (`2` in `backend/app/`, `2` in `scripts/`).
  - `mypy --config-file backend/pyproject.toml backend/app tests` -> `Success: no issues found in 88 source files`.
- **LF Line Endings**: Added `.gitattributes` (`* text=auto eol=lf` + binary rules) and normalized tracked text files to LF.
- **Standalone `backend/requirements-dev.txt`**: Added `-r requirements.in` to `backend/requirements-dev.in`, pinned pure-Python `hypothesis==6.155.7` (`py3-none-any`, avoiding unsigned `_native` `.pyd` Windows Application Control blocks on Python 3.11/3.12), recompiled universal 3.11+ lockfile (`77` packages), and verified standalone `pip install -r backend/requirements-dev.txt` in a fresh venv (`DEV_ONLY_IMPORTS_OK=1`).

### 2. Frontend Robustness & Expanded Test Coverage (Task 4)
- Added `frontend/src/components/ErrorBoundary.tsx` wrapping all routes in `App.tsx` (accessible `role="alert"` fallback with retry button, zero raw stack traces).
- Implemented 401 session-expired redirect flow (`registerUnauthorizedHandler` in `api/client.ts` + `AuthContext.tsx` + announced banner on `LoginPage.tsx`, never leaking raw backend text).
- Added consistent loading and empty states across `DashboardPage`, `StockoutRiskPage` (also corrected `1,000-trial` -> `500-trial`), `ExpiryPage`, `RedistributionPage`, `ProcurementPage`/`ProcurementTables`, `InsightsPage`, and `AuditLogPage`.
- Added `frontend/src/test/robustness.test.tsx` and `frontend/src/test/pages.coverage.test.tsx` covering `ErrorBoundary`, 401 redirect, `DecisionDialog` focus trap + Escape restoration + approve/reject + live announcements, UI RBAC (`viewer` and `facility_manager`), full `api/client.ts` error mapping, and empty/error/filter states across all pages.
- **Measured on Windows x64 / Node `v26.13.0` (`npm run test:coverage`)**: **`26/26 passed` (5 files)**, **`93.33%` statements / `81.43%` branches / `94.16%` functions / `94.55%` lines** (`src/api/client.ts`: `98.66%` stmts / `93.02%` branches; `src/components/`: `99.08%` stmts / `92.50%` branches), **`0` `vitest-axe` violations**; `tsc --noEmit` `0`, `eslint src` `0`, `vite build` `256 ms`.

### 3. Portability Preflight, Multi-Runtime Matrix & Security Lockout Test (Tasks 5 & 6)
- Added Python `>= 3.11` and Node `package.json` `engines` semver preflight checks to `scripts/tasks.py setup` with unit tests in `tests/unit/test_tasks_preflight.py`.
- Added `test_login_lockout_expires_automatically_and_doubles_on_repeat_strike` in `tests/unit/test_phase0_foundation.py` and documented the per-username lockout DoS trade-off, duration (`300 s` base doubling up to `3600 s`), and layered mitigation in `SECURITY.md`.
- Updated `.github/workflows/ci.yml` to matrix `backend` on Python `["3.11", "3.12"]` (with `check_function_length.py` and `mypy backend/app tests`), `frontend` on Node `["22", "24"]`, plus `e2e` (NOT RUN remotely on GitHub Actions).
- **Verified Multi-Runtime Matrix (Windows x64, fresh isolated environments)**:
  - **Python `3.11.9`** (signed via `py install 3.11`, standalone `backend/requirements-dev.txt`): **`93 passed in 44.07s`** (`PIP=0 PYTEST=0`)
  - **Python `3.12.10`** (signed via `py install 3.12`, standalone `backend/requirements-dev.txt`): **`93 passed in 55.98s`** (`PIP=0 PYTEST=0`)
  - **Python `3.13.14`** (standalone `backend/requirements-dev.txt`): **`93 passed in 44.40s`** (`PIP=0 PYTEST=0`)
  - **Python `3.14.6`** (`pytest --cov=app --cov-branch`): **`93 passed`** (0 warnings), **`94.16%` aggregate `app/`** (`3,513/3,667` stmts, `452/544` branches), **`98.88%` aggregate `app/domain/`** (`1,476/1,486` stmts, `292/302` branches, 20 files), lowest domain module `backend/app/domain/forecast_models.py` at **`93.81%`**.
  - **Node `v22.23.5`** (official nodejs.org x64 zip): `npm ci` PASS, `npm run build` PASS (`280 ms`), `vitest --coverage`: **`26/26 passed`** (`93.33%` stmts / `81.43%` branches)
  - **Node `v24.23.0`** (official nodejs.org x64 zip): `npm ci` PASS, `npm run build` PASS, `vitest --coverage`: **`26/26 passed`** (`93.33%` stmts / `81.43%` branches)
  - **Node `v26.13.0`** (host Node): `npm ci` PASS, `npm run build` PASS (`256 ms`), `vitest --coverage`: **`26/26 passed`** (`93.33%` stmts / `81.43%` branches)

### 4. Final Re-Measurements on Final Code (Task 2 — Windows x64, Python `3.14.6`, Node `v26.13.0`)
- **`scripts/benchmark.py` (3 uncontended sequential runs via `python -m scripts.benchmark`, 280 active pairs)**:
  - Run 1: cold recompute min `1.984 s` / median `2.064 s` / max `2.180 s` (`PASS`); cached `/api/v1/dashboard` p50 `3.39 ms` / p95 `5.12 ms` / p99 `5.67 ms` (`PASS`)
  - Run 2: cold recompute min `1.938 s` / median `1.990 s` / max `2.109 s` (`PASS`); cached `/api/v1/dashboard` p50 `3.29 ms` / p95 `4.35 ms` / p99 `4.84 ms` (`PASS`)
  - Run 3: cold recompute min `1.856 s` / median `2.025 s` / max `2.034 s` (`PASS`); cached `/api/v1/dashboard` p50 `3.46 ms` / p95 `5.46 ms` / p99 `5.99 ms` (`PASS`)
  - 3-run median summary: **2.025 s cold recompute** (`1.856–2.180 s`, `< 5.0 s`), **5.12 ms cached dashboard p95** (`4.35–5.46 ms`, `< 300 ms`).
- **`scripts/tasks.py e2e`**: **`1 passed (25.0 s)`**, 0 WCAG 2.2 AA violations, dark-header focus contrast `>= 3.0:1`, `prefers-reduced-motion` PASS, `forced-colors` PASS, 200% (`640px`) & 400% (`320px`) zoom reflow PASS, 0 CSP/console errors.
- **`scripts/tasks.py security`**: `bandit -r backend/app -ll` -> **0 issues** across `8,505` LOC (`0` `#nosec`); `pip-audit -r backend/requirements.txt` -> **No known vulnerabilities found**; `npm audit --audit-level=moderate` -> **0 vulnerabilities**; `scripts/secret_scan.py` -> **0 findings**.
- **`scripts/tasks.py lint`**: `ruff format --check` (`95` files), `ruff check` (`0`), `check_function_length.py` (`0` violations across `77` files), `mypy` (`0` errors across `88` files), `eslint src` (`0`), `tsc --noEmit` (`0`).

### 5. Final Packaging, Privacy & Clean Extracted-Archive Verification (Task 7)
- `git log --format='%an %ae %cn %ce' | sort -u` -> single unique placeholder identity (`MedFlow Maintainer maintainer@medflow.example MedFlow Maintainer maintainer@medflow.example`).
- `scripts/tasks.py clean` + `scripts/tasks.py package` -> built `dist-package/medflow-ai-submission.zip` from `git archive HEAD` (`196` tracked entries):
  - Forbidden entries (`.git`, `__pycache__`, `.pyc`, `.coverage`, `node_modules`, `dist`, `.env`, `*.db`): `0`
  - CRLF text files inside extracted archive: `0` (100% LF via `.gitattributes`)
  - `.local-privacy-denylist.txt` present in repo root: `False`; audited extracted archive + `.git/config` + `git log` via `scripts/secret_scan.py --check-artefacts` with ephemeral derived local-identity denylist (`4` terms, deleted immediately afterward) -> `File findings: 0 | Git findings: 0` (`SCAN_EXIT=0`).
- **Full 8-step verification from extracted submission zip in a fresh folder (Windows x64, Python `3.14.6`, Node `v26.13.0`)**:
  - `py -3 scripts/tasks.py setup` -> **EXIT=0**
  - `py -3 scripts/tasks.py seed` -> **EXIT=0**
  - `py -3 scripts/tasks.py build-frontend` -> **EXIT=0**
  - `py -3 scripts/tasks.py lint` -> **EXIT=0**
  - `py -3 scripts/tasks.py test` -> **EXIT=0** (`93/93` backend, `24/24` contrast, `26/26` frontend)
  - `py -3 scripts/tasks.py e2e` -> **EXIT=0** (`1 passed`, `22.3 s`)
  - `py -3 scripts/tasks.py security` -> **EXIT=0** (`bandit` 0, `pip-audit` 0, `npm audit` 0, `secret_scan.py` 0)
  - `py -3 scripts/tasks.py benchmark` -> **EXIT=0** (`280` active pairs: cold recompute min `1.775 s` / median `1.883 s` / max `2.022 s` `< 5.0 s`; cached `/api/v1/dashboard` p50 `3.06 ms` / p95 `4.84 ms` / p99 `6.37 ms` `< 300 ms`)
  - Temporary extracted-archive directory deleted immediately after verification.


---

## Google Cloud Run Packaging Pass (User-Requested Standalone Container)

- Added hardened multi-stage `Dockerfile` (`node:24-slim` SPA builder -> non-root `python:3.12-slim` runtime), `.dockerignore`, and `scripts/cloudrun_entrypoint.py` (in-process single-worker Uvicorn with `APP_ENV=production` fail-fast secrets, idempotent SQLite cold-start seeding with zero password logging, `PORT` override, proxy headers, `server_header=False`).
- Added `tests/unit/test_cloudrun_entrypoint.py` (`4` unit tests verifying idempotency, zero password stdout/stderr leakage, Cloud Run port/proxy config, and Dockerfile/`.dockerignore` security hygiene).
- Verification executed on Windows x64 (Python `3.14.6`, Node `v26.13.0`):
  - `scripts/tasks.py lint` -> **EXIT=0** (`ruff format --check` 97 files, `ruff check` 0, `check_function_length.py` 0 violations across 77 files, `mypy` 0 errors across 89 files, `eslint` 0, `tsc` 0).
  - `pytest -c backend/pyproject.toml --cov=app --cov-report=term-missing` -> **`97 passed in 49.10s`** (0 warnings, **`94.13%`** total `app/` coverage).
  - `scripts/check_contrast.py` -> **`24/24 PASS`**; `bandit -r backend/app -ll -q` -> **0 issues**; `scripts/secret_scan.py` -> **0 file findings, 0 git findings**; `npm run test:coverage` -> **`26/26 passed`** (`93.33%` stmts / `81.43%` branches).
  - Local `docker build` / `docker run`: **NOT RUN** (Docker Desktop not installed locally; container image is built remotely by Google Cloud Build / Cloud Run).
