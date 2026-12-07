# MedFlow AI — Medicine Supply Intelligence Platform

**MedFlow AI** is an offline-first, deterministic, explainable medicine supply intelligence platform that predicts facility-level stockouts, flags batch-level expiry wastage under FEFO (First-Expiry-First-Out) consumption, recommends constraint-checked inter-facility stock redistributions, plans post-redistribution external procurement, and explains every recommendation with auditable numbers.

> **Safety & Privacy Notice:** MedFlow AI operates exclusively on **simulated aggregate facility-medicine inventory data**. It contains **zero patient data (no PHI/PII)**, never integrates with external hospitals or routing APIs, and **never auto-executes** physical transfers or purchases — every recommendation is a proposal requiring explicit human approval.

---

## Evaluator Map (Quick Inspection Guide by Criterion)

*(On Windows, run `py -3 scripts/tasks.py ...` or `python scripts/tasks.py ...`; on macOS/Linux, run `python3 scripts/tasks.py ...`.)*

| Criterion | Top 3 Files / Tests to Inspect | Key Verification Command |
| --- | --- | --- |
| **1. Code Quality** | [backend/app/domain/pipeline.py](backend/app/domain/pipeline.py), [scripts/check_function_length.py](scripts/check_function_length.py), [frontend/src/components/ErrorBoundary.tsx](frontend/src/components/ErrorBoundary.tsx) | `py -3 scripts/tasks.py lint` / `python3 scripts/tasks.py lint` (`ruff` + AST `<=40` guard + `mypy` + `tsc` + `eslint`) |
| **2. Security** | [backend/app/core/middleware.py](backend/app/core/middleware.py), [backend/app/core/rate_limit.py](backend/app/core/rate_limit.py), [tests/integration/test_security_controls.py](tests/integration/test_security_controls.py) | `py -3 scripts/tasks.py security` / `python3 scripts/tasks.py security` (`bandit`, `pip-audit`, `npm audit`, `secret_scan.py`) |
| **3. Efficiency** | [backend/app/domain/forecast_models.py](backend/app/domain/forecast_models.py), [backend/app/domain/depletion.py](backend/app/domain/depletion.py), [scripts/benchmark.py](scripts/benchmark.py) | `py -3 scripts/tasks.py benchmark` / `python3 scripts/tasks.py benchmark` (cold recompute + cached API p95) |
| **4. Testing** | [tests/unit/test_domain_forecast_and_backtest.py](tests/unit/test_domain_forecast_and_backtest.py), [tests/integration/test_openapi_doc_drift.py](tests/integration/test_openapi_doc_drift.py), [frontend/src/test/robustness.test.tsx](frontend/src/test/robustness.test.tsx) | `py -3 scripts/tasks.py test` / `python3 scripts/tasks.py test` (`97` backend + `26` frontend + `24` contrast) |
| **5. Accessibility** | [scripts/check_contrast.py](scripts/check_contrast.py), [frontend/src/test/e2e/a11y.spec.ts](frontend/src/test/e2e/a11y.spec.ts), [ACCESSIBILITY.md](ACCESSIBILITY.md) | `py -3 scripts/tasks.py e2e` / `python3 scripts/tasks.py e2e` (real Chromium Playwright axe + focus + zoom + media) |
| **6. Problem Statement Alignment** | [tests/e2e/test_demo_scenario_golden.py](tests/e2e/test_demo_scenario_golden.py), [backend/app/domain/explainer.py](backend/app/domain/explainer.py), [TRACEABILITY.md](TRACEABILITY.md) | `py -3 scripts/tasks.py seed` then `py -3 scripts/tasks.py run` (open `/demo`) |

---

## Architecture Overview

```mermaid
flowchart TD
    User["Authorized User (Supply Officer / Facility Manager / Viewer)"] --> SPA["React + TypeScript SPA (WCAG 2.2 AA, ErrorBoundary, Zero Inline Styles)"]
    SPA -->|"Same-Origin + HttpOnly SameSite=Strict JWT + CSRF Header"| MW["FastAPI Pure ASGI Security Middleware (CSP, HSTS, Rate Limit, Body Cap)"]
    MW --> API["REST API v1 (Strict Pydantic v2, RBAC, Facility BOLA)"]
    API --> SVC["Application Services (Auth, Analytics Cache, Redistribution, Procurement, Demo)"]
    SVC --> DOM["Pure Deterministic Domain Engine (mypy --strict)"]
    DOM -->|"1. Validate -> 2. Vectorised HW/SBA/EWMA -> 3. FEFO Monte Carlo -> 4. Expiry -> 5. Redistribution -> 6. Procurement -> 7. Explainability & KPIs"| DOM
    SVC --> DB[("SQLite WAL DB + Append-Only Audit Triggers")]
```

FastAPI serves both `/api/v1/*` and the compiled Vite frontend bundle (`frontend/dist`) on a single origin (`http://127.0.0.1:8000`).

---

## Supported & Tested Runtimes

- **Python (`>= 3.11`, enforced by `scripts/tasks.py setup` preflight):** Universal transitive lockfiles (`backend/requirements.txt`, standalone `backend/requirements-dev.txt`) are compiled via `uv pip compile --universal --python-version 3.11`.
  - **Tested locally on Windows x64:** **Python `3.11.9`**, **`3.12.10`**, **`3.13.14`**, and **`3.14.6`** — all **4** passed **`93/93`** backend tests from fresh virtualenvs installed with standalone `backend/requirements-dev.txt`.
- **Node.js (`^22.22.2 || ^24.15.0 || >=26.0.0`, enforced by `scripts/tasks.py setup` preflight):** `frontend/package.json` excludes unsupported Node 20 (incompatible with `vitest@5.1.2` and `jsdom@31.0.1`).
  - **Tested locally on Windows x64:** **Node `v22.23.5`**, **`v24.23.0`**, and **`v26.13.0`** (`npm 11.20.0`) — all **3** passed `npm ci`, `npm run build`, and **`26/26`** Vitest + axe tests (`93.33%` statements / `81.43%` branches).
- **NOT RUN locally:** Linux / macOS / WSL execution (WSL is not installed on the verification host), GNU `make`, and remote GitHub Actions CI (`.github/workflows/ci.yml` defines `backend` on Python `3.11`/`3.12`, `frontend` on Node `22`/`24`, and `e2e` matching local commands, and has **NOT been run remotely**).

---

## Quick Start (3 Commands, Offline, No API Keys)

### Option A — Cross-Platform Python Task Runner (Recommended: Windows, macOS, Linux)

**Windows (PowerShell or CMD):**
```powershell
py -3 scripts/tasks.py setup
py -3 scripts/tasks.py seed
py -3 scripts/tasks.py run
```
*(Or `python scripts/tasks.py ...` if `python` points to Python 3.11+.)*

**macOS / Linux:**
```bash
python3 scripts/tasks.py setup
python3 scripts/tasks.py seed
python3 scripts/tasks.py run
```

Open **`http://127.0.0.1:8000`** and sign in with one of the one-time generated demo passwords printed by `seed` (e.g., `officer_1` for Supply Officer access, `manager_a` for Facility Manager access, or `viewer_1` for read-only access). Optional password overrides are documented in [.env.example](.env.example).

### Option B — Plain Shell Commands (No Task Runner Required)

**Windows PowerShell:**
```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
Push-Location frontend; npm ci; npm run build; Pop-Location
$env:PYTHONPATH="backend"; .venv\Scripts\python.exe -m scripts.seed
$env:PYTHONPATH="backend"; .venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

**macOS / Linux:**
```bash
python3 -m venv .venv && .venv/bin/python -m pip install -r backend/requirements-dev.txt
(cd frontend && npm ci && npm run build)
PYTHONPATH=backend .venv/bin/python -m scripts.seed
PYTHONPATH=backend .venv/bin/python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

### Option C — Makefile (Thin Wrapper, NOT RUN via GNU `make`)

> **Note:** GNU `make` was not installed on the Windows verification host, so `Makefile` was **NOT executed locally**; it is a thin wrapper delegating every target (`setup`, `seed`, `build-frontend`, `run`, `test`, `e2e`, `lint`, `security`, `benchmark`, `package`, `clean`) to `scripts/tasks.py`.

```bash
make setup
make seed
make run
```

---

## Verification & Quality Commands

| Task | Windows (`py -3` / `python`) | macOS / Linux (`python3`) | What It Runs |
| --- | --- | --- | --- |
| Format, lint, AST guard & typecheck | `py -3 scripts/tasks.py lint` | `python3 scripts/tasks.py lint` | `ruff format --check`, `ruff check`, `check_function_length.py` (`<=40` lines), `mypy` (`backend/app` + `tests`), `eslint`, `tsc --noEmit` |
| Full tests + coverage + contrast | `py -3 scripts/tasks.py test` | `python3 scripts/tasks.py test` | `pytest --cov=app --cov-branch`, `check_contrast.py` (24 pairs), `npm run test:coverage` |
| Real Chromium Playwright E2E & a11y | `py -3 scripts/tasks.py e2e` | `python3 scripts/tasks.py e2e` | Isolated temp DB -> seed -> start FastAPI -> Playwright (`axe`, dark-header focus contrast, reduced-motion, forced-colors, 200%/400% zoom) -> tear down |
| Security & secret/hygiene audit | `py -3 scripts/tasks.py security` | `python3 scripts/tasks.py security` | `bandit`, `pip-audit`, `npm audit`, `secret_scan.py` |
| Performance benchmark | `py -3 scripts/tasks.py benchmark` | `python3 scripts/tasks.py benchmark` | `python -m scripts.benchmark` (cold 280-pair recompute + 100 cached `/api/v1/dashboard` requests) |
| Clean submission archive + privacy scan | `py -3 scripts/tasks.py package` | `python3 scripts/tasks.py package` | `git archive HEAD` -> extract -> `secret_scan.py --check-artefacts` (LF endings, no `.git`, no ignored files) |
| Clean caches, build & DB artefacts | `py -3 scripts/tasks.py clean` | `python3 scripts/tasks.py clean` | Removes `__pycache__`, `.coverage`, caches, `frontend/dist`, local `data/*.db*`, `dist-package` |

---

## Canonical Demo Scenario Walkthrough (Facilities A / B / C)

After signing in as `officer_1`, navigate to **Demo Scenario (`/demo`)**, which reproduces the problem statement at persisted simulation date **`2026-06-30`** with realistic seeded demand/lead-time variance:

| Medicine | Facility A | Facility B | Facility C | Initial Condition & Constrained Transfer Proposal |
| --- | ---: | ---: | ---: | --- |
| **Medicine X** | **5** (`~3.9d`, CRITICAL) | **100** (surplus + expiring batch) | **20** | **Facility B -> Facility A** (`20` units from `DEMO-B-X-01`): est. stockout prob. `99.4% -> <1%` (`MEDIUM`), avoids `20` wasted units (`$50.00`) |
| **Medicine Y** | **80** (surplus + expiring batch) | **10** (`~5.4d`, CRITICAL) | **15** | **Facility A -> Facility B** (`25` units from `DEMO-A-Y-01`): est. stockout prob. `95.8% -> <1%` (`MEDIUM`), avoids `19` wasted units (`$28.50`) |
| **Medicine Z** | **20** | **15** (`~6.5d`, CRITICAL) | **120** (surplus + expiring batch) | **Facility C -> Facility B** (`28` units from `DEMO-C-Z-01`): est. stockout prob. `90.2% -> <1%` (`MEDIUM`), avoids `28` wasted units (`$28.00`) |

1. Click **Run Redistribution Optimizer (Demo)** -> creates deduplicated optimizer proposals attributed to inactive `system_optimizer` (`proposal_source="OPTIMIZER"`).
2. Click **Approve Transfer** -> re-validates all 7 hard constraints against live DB state (`409` if invalidated or expired), reserves batch stock, updates realised KPIs, and appends an immutable audit record.
3. Click **Simulate Completion** -> delivers reserved stock to the receiving facility and recalculates post-transfer stockout risks.
4. Click **Reset Demo Scenario** -> deterministically restores the canonical initial A/B/C inventory.

---

## Core Algorithms & Pipeline

All intelligence runs locally in a strict 7-stage deterministic pipeline anchored to `simulation_metadata.as_of_date` (never the wall clock):

1. **Input Validation** (`backend/app/domain/validation.py`): Rejects negative values, duplicates, impossible dates, and unknown IDs; flags missing days (`HIGH_MISSING_DATA` above 30%) and `< 7`-day history (`UNKNOWN` risk unless usable stock is `0 -> CRITICAL`).
2. **Demand Forecasting** (`forecast_models.py`, `forecasting.py`): Batch-vectorised damped-trend additive Holt-Winters (`period=7`, `phi=0.90`) for continuous series (`>= 28` days), Croston-SBA for intermittent demand (`>= 40%` zero days), EWMA fallback (`7–27` days), and empirical residual bootstrap `P10 / P50 / P90` bands over a unified **60-day horizon**.
3. **FEFO Depletion & Stockout Risk** (`fefo_helpers.py`, `depletion.py`): Depletes **usable non-expired batches only** in FEFO order; runs seeded vectorised 500-trial Monte Carlo simulation for stockout probability before supplier replenishment (displayed with finite-sample `<1%` / `>99%` bounds rather than false certainty); reports right-censored `"No stockout within 60-day horizon"` when stock survives 60 days.
4. **Expiry Intelligence** (`expiry.py`): Projects FEFO consumption per batch before expiry date, quantifies avoidable wastage in units & USD cost, and recommends `PRIORITISE_USE`, `REDISTRIBUTE`, `REDUCE_NEXT_ORDER`, or `FLAG_FOR_APPROVED_DISPOSAL`.
5. **Smart Redistribution** (`redistribution_constraints.py`, `redistribution_scoring.py`, `redistribution_builder.py`, `redistribution.py`): Urgency-ranked greedy allocator enforcing all **7 hard constraints** (donor safety stock retention, `P10` stockout time >= transit + `0.5`-day dispatch buffer, `>= 14` days shelf life on arrival + receiver consumption before expiry, vehicle capacity, `<= 250 km` road distance, cold-chain compatibility, and zero double-allocation) both at generation time and live on approval/completion (`409 Conflict`).
6. **Intelligent Procurement** (`procurement.py`): Runs **post-redistribution**, computing unified safety stock $\text{SS} = z \sqrt{\mu_L \sigma_d^2 + \mu_d^2 \sigma_L^2}$ ($z = 1.645$), net available supply (usable + on-order + approved inbound transfers), reorder points, MOQ/pack-size rounding, shelf-life/storage caps, and order-by dates.
7. **Deterministic Explainability & KPIs** (`explainer.py`, `insights_kpi.py`): Generates structured plain-English rationale, exact numeric evidence, model assumptions, and data-quality flags directly from computed figures, strictly separating **Approved/Completed** KPIs from **Potential (Proposed)** KPIs.

---

## Measured Verification Results (Windows x64)

| Check | Platform Measured | Measured Result |
| --- | --- | --- |
| Backend Tests & Coverage (`pytest --cov=app --cov-branch`, warnings-as-errors) | Windows x64 — Python `3.14.6` (plus `93/93` pre-Cloud-Run suite on `3.11.9`, `3.12.10`, `3.13.14`) | **97/97 passed** (0 warnings, incl. 4 Cloud Run entrypoint/Dockerfile unit tests); **94.13% total `app/`** (`3,508/3,663` stmts, `478/544` branches); **`app/domain/` 98.88% aggregate** (`1,476/1,486` stmts, `292/302` branches, 20 files; lowest `redistribution.py`: `93.75%`) |
| Frontend Tests & Coverage (`vitest run --coverage`) | Windows x64 — Node `v26.13.0` (plus `26/26` on `v22.23.5` & `v24.23.0`) | **26/26 passed** (5 files); **93.33% statements / 81.43% branches / 94.16% functions / 94.55% lines** (`src/api/client.ts`: `98.66%` stmts, `src/components/`: `99.08%` stmts); **0 axe violations** across all views, `ErrorBoundary`, 401 redirect, RBAC, empty & error states |
| Real Chromium Playwright E2E (`scripts/tasks.py e2e`) | Windows x64 — Python `3.14.6`, Node `v26.13.0`, Chromium | **1/1 passed** (`25.0 s`), **0 WCAG 2.2 AA violations**, dark-header focus contrast `>= 3.0:1`, `prefers-reduced-motion` PASS, `forced-colors` PASS, `200%` (`640px`) & `400%` (`320px`) reflow PASS, **0 CSP/console errors** |
| WCAG 2.2 AA Static Token Contrast (`check_contrast.py`) | Windows x64 — Python `3.14.6` | **24/24 PASS** (`4.76:1` to `17.74:1`, including all 6 focus-ring surfaces) |
| Lint, Strict Types & Function Length (`scripts/tasks.py lint`) | Windows x64 — Python `3.14.6`, Node `v26.13.0` | `ruff` 97 files clean; `check_function_length.py`: **0 violations** (`<= 40` physical lines across 77 `backend/app/` files); `mypy`: **0 errors** across 89 files (`backend/app` + `tests`); `0` `# type: ignore`; `0` `# noqa: E402`; `eslint` & `tsc` 0 errors |
| Static & Dependency Security (`bandit`, `pip-audit`, `npm audit`, `secret_scan.py`) | Windows x64 — Python `3.14.6`, Node `v26.13.0` | **0 Bandit issues** (`8,505` LOC, `0` `#nosec`), **0 Python CVEs**, **0 npm vulnerabilities**, **0 secret/artefact/privacy leaks** |
| Analytics & API Benchmark (`python -m scripts.benchmark`, 3 uncontended runs, 280 pairs) | Windows x64 — Python `3.14.6` | Cold recompute median across 3 runs: **2.025 s** (`1.856–2.180 s`, target `< 5.0 s`); Cached `/api/v1/dashboard` p95 median across 3 runs: **5.12 ms** (`4.35–5.46 ms`, target `< 300 ms`) |

---

## REST API Surface (Verified Against Live OpenAPI)

All 25 `/api/v1` endpoints below are checked against the live FastAPI OpenAPI schema by `tests/integration/test_openapi_doc_drift.py` (every endpoint except `/api/v1/health` and `/api/v1/auth/login` requires an authenticated `HttpOnly; SameSite=Strict` JWT cookie; all `POST` mutations except `/api/v1/auth/login` require `X-CSRF-Token`):

- **Health & Auth:** `GET /api/v1/health`, `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`
- **Dashboard & Catalog:** `GET /api/v1/dashboard`, `GET /api/v1/facilities`, `GET /api/v1/medicines`
- **Stockout, Expiry & Insights:** `GET /api/v1/stockout-risk`, `GET /api/v1/stockout-risk/{facility_id}/{medicine_id}/projection`, `GET /api/v1/expiry-risk`, `GET /api/v1/insights`
- **Redistribution Governance:** `GET /api/v1/redistribution/proposals`, `POST /api/v1/redistribution/proposals`, `POST /api/v1/redistribution/generate`, `POST /api/v1/redistribution/proposals/{proposal_id}/approve`, `POST /api/v1/redistribution/proposals/{proposal_id}/reject`, `POST /api/v1/redistribution/proposals/{proposal_id}/complete`
- **Procurement Planning:** `GET /api/v1/procurement/recommendations`, `GET /api/v1/procurement/proposals`, `POST /api/v1/procurement/proposals`, `POST /api/v1/procurement/proposals/{proposal_id}/approve`, `POST /api/v1/procurement/proposals/{proposal_id}/reject`
- **Canonical Demo & Audit:** `GET /api/v1/demo/scenario`, `POST /api/v1/demo/reset`, `GET /api/v1/audit-logs`

---

## Deploy to Google Cloud Run (Full Python FastAPI + React SPA)

MedFlow AI includes a hardened multi-stage [Dockerfile](Dockerfile) (`node:24-slim` SPA builder -> non-root `python:3.12-slim` runtime), [.dockerignore](.dockerignore), and [scripts/cloudrun_entrypoint.py](scripts/cloudrun_entrypoint.py) for single-origin production deployment on **Google Cloud Run**.

> **Important Cloud Run Architecture Notes:**
> - **Single-instance SQLite (`--max-instances=1`)**: Because MedFlow AI uses an embedded SQLite WAL database and in-memory analytics cache, deploy with `--max-instances=1` (and single Uvicorn worker, enforced by `scripts/cloudrun_entrypoint.py`). Container storage on Cloud Run is ephemeral: on every cold start, `scripts/cloudrun_entrypoint.py` deterministically seeds both the 10x30 `main` network and the canonical `A/B/C` demo scenario without logging plaintext passwords.
> - **Fail-fast production secrets**: The container defaults to `APP_ENV=production` (`Secure` + `HttpOnly` + `SameSite=Strict` cookies, HSTS, `/docs` disabled, empty CORS allow-list) and refuses to start unless `JWT_SECRET_KEY` (`>= 32` random chars) is provided via Cloud Run Secrets or environment variables. Supply explicit `SEED_OFFICER1_PASSWORD`, `SEED_OFFICER2_PASSWORD`, `SEED_MANAGER_PASSWORD`, and `SEED_VIEWER_PASSWORD` values so demo accounts are reachable without logging generated passwords.

### Option 1 — Deploy via `gcloud` CLI (Cloud Build builds the Dockerfile remotely; no local Docker required)

```bash
# 1. Authenticate and target your Google Cloud project (billing enabled)
gcloud auth login
gcloud config set project YOUR_GCP_PROJECT_ID
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com

# 2. Generate a strong JWT secret and demo passwords locally (never commit these)
#    Windows: py -3 -c "import secrets; print(secrets.token_urlsafe(48))"
#    macOS/Linux: python3 -c "import secrets; print(secrets.token_urlsafe(48))"

# 3. Build and deploy directly from source to Cloud Run
gcloud run deploy medflow-ai \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --max-instances 1 \
  --memory 1Gi \
  --cpu 1 \
  --set-env-vars "APP_ENV=production,JWT_SECRET_KEY=REPLACE_WITH_48_CHAR_SECRET,SEED_OFFICER1_PASSWORD=REPLACE_PW_1,SEED_OFFICER2_PASSWORD=REPLACE_PW_2,SEED_MANAGER_PASSWORD=REPLACE_PW_3,SEED_VIEWER_PASSWORD=REPLACE_PW_4"
```

*(For stronger secret hygiene in shared GCP projects, store `JWT_SECRET_KEY` and `SEED_*_PASSWORD` in Google Cloud Secret Manager and pass `--set-secrets` instead of `--set-env-vars`.)*

### Option 2 — Deploy from GitHub in Google Cloud Console (Zero Local CLI)

1. Open **Google Cloud Console -> Cloud Run -> Deploy container -> Service**.
2. Choose **Continuously deploy from a repository (Source repository)** and connect your `MedFlow-AI` GitHub repository (`main` branch, build type **Dockerfile**, path `/Dockerfile`).
3. Under **Container(s), Volumes, Networking, Security**:
   - Set **Maximum number of instances** to `1`, **Memory** to `1 GiB`, **Container port** to `8080`.
   - Under **Variables & Secrets**, add `APP_ENV=production`, `JWT_SECRET_KEY` (`>= 32` random chars), and `SEED_OFFICER1_PASSWORD` / `SEED_OFFICER2_PASSWORD` / `SEED_MANAGER_PASSWORD` / `SEED_VIEWER_PASSWORD`.
   - Under **Health checks**, point the liveness/startup HTTP probe to `/api/v1/health`.
4. Choose **Allow public access** (MedFlow AI enforces its own cookie JWT authentication on every view and protected API endpoint) and click **Create**.

---

## Scope Boundaries & Documentation Index

- **Explicitly cut P2 stretch items** (to focus depth on P0 + P1 + security/a11y hardening): CSV import/export, What-If scenario workbench, and `docker-compose.yml`. A standalone multi-stage [Dockerfile](Dockerfile) + [scripts/cloudrun_entrypoint.py](scripts/cloudrun_entrypoint.py) was added on user request specifically for Google Cloud Run deployment.
- **Project Documentation:**
  - [PLAN.md](PLAN.md) — Architecture, data model, API surface, algorithms, and approved amendments
  - [ASSUMPTIONS.md](ASSUMPTIONS.md) — Domain, statistical, operational, and scope assumptions
  - [SECURITY.md](SECURITY.md) — STRIDE threat model, OWASP Top 10 / API Top 10 mapping, lockout trade-offs, honest limitations
  - [ACCESSIBILITY.md](ACCESSIBILITY.md) — Automated/agent-driven vs. human WCAG 2.2 AA matrix & checklist
  - [TRACEABILITY.md](TRACEABILITY.md) — 1:1 requirement-to-code-to-API-to-test-to-UI mapping
  - [REVIEW_LOG.md](REVIEW_LOG.md) — Phase-by-phase executed commands, results, and root-cause fixes
  - [FINAL_REVIEW.md](FINAL_REVIEW.md) — Hostile external audit across all 6 evaluation criteria and explicit NOT RUN list
