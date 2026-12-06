# MedFlow AI — Medicine Supply Intelligence Platform

**MedFlow AI** is an offline-first, deterministic, explainable medicine supply intelligence platform that predicts facility-level stockouts, flags batch-level expiry wastage under FEFO (First-Expiry-First-Out) consumption, recommends constraint-checked inter-facility stock redistributions, plans post-redistribution external procurement, and explains every recommendation with auditable numbers.

> **Safety & Privacy Notice:** MedFlow AI operates exclusively on **simulated aggregate facility-medicine inventory data**. It contains **zero patient data (no PHI/PII)**, never integrates with external hospitals or routing APIs, and **never auto-executes** physical transfers or purchases — every recommendation is a proposal requiring explicit human approval.

---

## Evaluator Map (Quick Inspection Guide by Criterion)

| Criterion | Top 3 Files / Tests to Inspect | Key Verification Command |
| --- | --- | --- |
| **1. Code Quality** | [backend/app/domain/pipeline.py](backend/app/domain/pipeline.py), [backend/app/domain/redistribution.py](backend/app/domain/redistribution.py), [frontend/src/components/RedistributionTable.tsx](frontend/src/components/RedistributionTable.tsx) | `python scripts/tasks.py lint` (`ruff` + `mypy --strict` + `tsc` + `eslint`) |
| **2. Security** | [backend/app/core/middleware.py](backend/app/core/middleware.py), [backend/app/core/rate_limit.py](backend/app/core/rate_limit.py), [tests/integration/test_security_controls.py](tests/integration/test_security_controls.py) | `python scripts/tasks.py security` (`bandit`, `pip-audit`, `npm audit`, `secret_scan.py`) |
| **3. Efficiency** | [backend/app/domain/forecast_models.py](backend/app/domain/forecast_models.py), [backend/app/domain/depletion.py](backend/app/domain/depletion.py), [scripts/benchmark.py](scripts/benchmark.py) | `python scripts/tasks.py benchmark` (cold recompute + cached API p95) |
| **4. Testing** | [tests/unit/test_domain_forecast_and_backtest.py](tests/unit/test_domain_forecast_and_backtest.py), [tests/property/test_redistribution_properties.py](tests/property/test_redistribution_properties.py), [tests/integration/test_openapi_doc_drift.py](tests/integration/test_openapi_doc_drift.py) | `python scripts/tasks.py test` (`74` backend tests + `14` frontend tests + contrast) |
| **5. Accessibility** | [scripts/check_contrast.py](scripts/check_contrast.py), [frontend/src/test/e2e/a11y.spec.ts](frontend/src/test/e2e/a11y.spec.ts), [ACCESSIBILITY.md](ACCESSIBILITY.md) | `python scripts/tasks.py e2e` (real Chromium Playwright axe + focus + zoom + media) |
| **6. Problem Statement Alignment** | [tests/e2e/test_demo_scenario_golden.py](tests/e2e/test_demo_scenario_golden.py), [backend/app/domain/explainer.py](backend/app/domain/explainer.py), [TRACEABILITY.md](TRACEABILITY.md) | `python scripts/tasks.py seed` then `python scripts/tasks.py run` (open `/demo`) |

---

## Architecture Overview

```mermaid
flowchart TD
    User["Authorized User (Supply Officer / Facility Manager / Viewer)"] --> SPA["React + TypeScript SPA (WCAG 2.2 AA, Zero Inline Styles)"]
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

- **Python:** Universal transitive lockfiles (`backend/requirements.txt`, `backend/requirements-dev.txt`) are compiled for **Python `3.11+`** (`uv pip compile --universal --python-version 3.11`).
  - **Tested locally (Windows):** Python **`3.13.14`** (`74/74` backend tests passed) and Python **`3.14.6`** (`74/74` backend tests passed).
  - **Not tested locally:** Python `3.11` and `3.12` execution (unsigned `uv`-managed CPython binaries are blocked by Windows Application Control on the verification host) and Linux/macOS/WSL execution (WSL is not installed on the verification host).
- **Node.js:** `frontend/package.json` sets `"engines": { "node": "^22.22.2 || ^24.15.0 || >=26.0.0" }` (Node 20 is incompatible with `vitest@5.1.2` and `jsdom@31.0.1`).
  - **Tested locally (Windows):** Node **`26.13.0`** / `npm 11.20.0` (`npm ci`, `tsc`, `eslint`, `vitest`, `vite build`, Playwright Chromium).
  - **Not tested locally:** Node `22.x` and `24.x` (not installed on the verification host).
- **GitHub Actions CI (`.github/workflows/ci.yml`):** Includes `backend`, `frontend`, and `e2e` jobs matching the verified local commands, but **has not been executed remotely on GitHub Actions**.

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
.venv\Scripts\python.exe -m pip install -r backend/requirements.txt -r backend/requirements-dev.txt
Push-Location frontend; npm ci; npm run build; Pop-Location
.venv\Scripts\python.exe scripts/seed.py
$env:PYTHONPATH="backend"; .venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

**macOS / Linux:**
```bash
python3 -m venv .venv && .venv/bin/python -m pip install -r backend/requirements.txt -r backend/requirements-dev.txt
(cd frontend && npm ci && npm run build)
.venv/bin/python scripts/seed.py
PYTHONPATH=backend .venv/bin/python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

### Option C — Makefile (Thin Wrapper, Untested via GNU `make`)

> **Note:** GNU `make` was not installed on the Windows verification host, so `Makefile` was not executed directly; it is a thin wrapper delegating every target (`setup`, `seed`, `build-frontend`, `run`, `test`, `e2e`, `lint`, `security`, `benchmark`, `package`, `clean`) to `scripts/tasks.py`.

```bash
make setup
make seed
make run
```

---

## Verification & Quality Commands

*(On Windows, substitute `py -3` or `python` for `python3`.)*

| Task | Command (`scripts/tasks.py`) | What It Runs |
| --- | --- | --- |
| Format, lint & strict typecheck | `python3 scripts/tasks.py lint` | `ruff format --check`, `ruff check`, `mypy --strict` on `domain/`, `eslint`, `tsc --noEmit` |
| Full unit/property/integration/golden + coverage + contrast | `python3 scripts/tasks.py test` | `pytest -c backend/pyproject.toml --cov=app --cov-branch`, `check_contrast.py` (24 pairs), `npm run test:coverage` |
| Real Chromium Playwright E2E & WCAG 2.2 AA audit | `python3 scripts/tasks.py e2e` | Isolated temp DB -> seed -> start FastAPI -> run Playwright (`axe`, focus contrast, reduced-motion, forced-colors, 200%/400% zoom) -> tear down |
| Security & secret/hygiene audit | `python3 scripts/tasks.py security` | `bandit`, `pip-audit`, `npm audit`, `secret_scan.py` |
| Performance benchmark | `python3 scripts/tasks.py benchmark` | Cold 280-pair analytics recompute + 100 cached `/api/v1/dashboard` requests |
| Clean submission archive + privacy scan | `python3 scripts/tasks.py package` | `git archive HEAD` -> extract -> `secret_scan.py --check-artefacts` (no `.git`, no ignored files) |
| Clean caches, build & DB artefacts | `python3 scripts/tasks.py clean` | Removes `__pycache__`, `.coverage`, caches, `frontend/dist`, local `data/*.db*`, `dist-package` |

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

## Measured Verification Results

| Check | Measured Result |
| --- | --- |
| Backend Tests & Coverage (`pytest --cov=app --cov-branch`, warnings-as-errors) | **74/74 passed** (0 warnings) on Python **3.14.6** and **3.13.14**; **93.90% total** branch+statement coverage; **`app/domain/` 98.73% aggregate** (lowest module `redistribution.py`: `90.62%`, all 20 modules `>= 90%`) |
| Frontend Tests & Coverage (`vitest run --coverage`) | **14/14 passed** on Node **26.13.0**; **81.81% statements / 83.68% lines** (`96.03%` on `src/components/`), **0 axe violations** across all 9 views |
| Real Chromium Playwright E2E (`scripts/tasks.py e2e`) | **1/1 passed** (`22.4 s`), **0 WCAG 2.2 AA violations**, dark-header focus-ring contrast `>= 3.0:1`, `prefers-reduced-motion` PASS, `forced-colors` PASS, `200%` (`640px`) & `400%` (`320px`) reflow PASS, **0 CSP/console errors** |
| WCAG 2.2 AA Static Token Contrast (`check_contrast.py`) | **24/24 PASS** (`4.76:1` to `17.74:1`, including all 6 focus-ring surfaces) |
| Static & Dependency Security (`bandit`, `pip-audit`, `npm audit`, `secret_scan.py`) | **0 Bandit issues**, **0 Python CVEs**, **0 npm vulnerabilities**, **0 secret/artefact leaks** |
| Analytics & API Benchmark (`benchmark.py`, 280 active pairs) | Full cold recompute: **2.150 s median** (`1.877–2.474 s`, target `< 5.0 s`); Cached `/api/v1/dashboard` (100 reqs): **5.88 ms p95** (target `< 300 ms`) |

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

## Scope Boundaries & Documentation Index

- **Explicitly cut P2 stretch items** (to focus depth on P0 + P1 + security/a11y hardening): CSV import/export, What-If scenario workbench, and Docker/docker-compose.
- **Project Documentation:**
  - [PLAN.md](PLAN.md) — Architecture, data model, API surface, algorithms, and approved amendments
  - [ASSUMPTIONS.md](ASSUMPTIONS.md) — Domain, statistical, operational, and scope assumptions
  - [SECURITY.md](SECURITY.md) — STRIDE threat model, OWASP Top 10 / API Top 10 mapping, honest limitations
  - [ACCESSIBILITY.md](ACCESSIBILITY.md) — Automated/agent-driven vs. human WCAG 2.2 AA matrix & checklist
  - [TRACEABILITY.md](TRACEABILITY.md) — 1:1 requirement-to-code-to-API-to-test-to-UI mapping
  - [REVIEW_LOG.md](REVIEW_LOG.md) — Phase-by-phase executed commands, results, and root-cause fixes
  - [FINAL_REVIEW.md](FINAL_REVIEW.md) — Hostile external audit across all 6 evaluation criteria and explicit untested-items list
