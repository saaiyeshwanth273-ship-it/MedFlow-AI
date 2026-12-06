# MedFlow AI — Medicine Supply Intelligence Platform

**MedFlow AI** is an offline-first, deterministic, explainable medicine supply intelligence platform that predicts facility-level stockouts, flags batch-level expiry wastage under FEFO (First-Expiry-First-Out) consumption, recommends constraint-checked inter-facility stock redistributions, plans post-redistribution external procurement, and explains every recommendation with auditable numbers.

> **Safety & Privacy Notice:** MedFlow AI operates exclusively on **simulated aggregate facility-medicine inventory data**. It contains **zero patient data (no PHI/PII)**, never integrates with external hospitals or routing APIs, and **never auto-executes** physical transfers or purchases — every recommendation is a proposal requiring explicit human approval.

---

## Architecture Overview

```mermaid
flowchart TD
    User["Authorized User (Supply Officer / Facility Manager / Viewer)"] --> SPA["React + TypeScript SPA (WCAG 2.2 AA, Zero Inline Styles)"]
    SPA -->|"Same-Origin HTTPS/HTTP + HttpOnly JWT + CSRF Header"| MW["FastAPI Pure ASGI Security Middleware (CSP, Rate Limit, Body Cap)"]
    MW --> API["REST API v1 (Strict Pydantic v2, RBAC, Facility BOLA)"]
    API --> SVC["Application Services (Auth, Analytics Cache, Redistribution, Procurement, Demo)"]
    SVC --> DOM["Pure Deterministic Domain Engine (mypy --strict)"]
    DOM -->|"1. Validate -> 2. Vectorised HW/SBA/EWMA -> 3. FEFO Monte Carlo -> 4. Expiry -> 5. Redistribution -> 6. Procurement -> 7. Explainability & KPIs"| DOM
    SVC --> DB[("SQLite WAL DB + Append-Only Audit Triggers")]
```

FastAPI serves both `/api/v1/*` and the compiled Vite frontend bundle (`frontend/dist`) on a single origin (`http://127.0.0.1:8000`).

---

## Quick Start (3 Commands, Offline, No API Keys)

**Prerequisites:** Python `3.11+` (verified on Python `3.14.6`) and Node.js `20+` with `npm` (verified on Node `26.13.0` / `npm 11.20.0`).

### Option A — Cross-Platform Python Task Runner (Recommended: Windows, macOS, Linux)

```bash
python3 scripts/tasks.py setup
python3 scripts/tasks.py seed
python3 scripts/tasks.py run
```

Open **`http://127.0.0.1:8000`** and sign in with one of the one-time generated demo passwords printed by `seed` (e.g., `officer_1` for full Supply Officer access, `manager_a` for Facility Manager access, or `viewer_1` for read-only access). You can optionally override passwords via environment variables (`SEED_OFFICER1_PASSWORD`, `SEED_OFFICER2_PASSWORD`, `SEED_MANAGER_PASSWORD`, `SEED_VIEWER_PASSWORD`; see [.env.example](.env.example)).

### Option B — Plain Shell Commands (No Task Runner Required)

**macOS / Linux:**
```bash
python3 -m venv .venv && .venv/bin/python -m pip install -r backend/requirements.txt -r backend/requirements-dev.txt
(cd frontend && npm ci && npm run build)
.venv/bin/python scripts/seed.py
PYTHONPATH=backend .venv/bin/python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

**Windows PowerShell:**
```powershell
python3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend/requirements.txt -r backend/requirements-dev.txt
Push-Location frontend; npm ci; npm run build; Pop-Location
.venv\Scripts\python.exe scripts/seed.py
$env:PYTHONPATH="backend"; .venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

### Option C — Makefile (Thin Wrapper)

> **Note:** On Windows hosts without GNU `make`, `Makefile` was not executed directly; it is a thin wrapper delegating every target (`setup`, `seed`, `build-frontend`, `run`, `test`, `lint`, `security`, `benchmark`, `clean`) to `python3 scripts/tasks.py <target>`.

```bash
make setup
make seed
make run
```

---

## Verification & Quality Commands

| Task | Command (`scripts/tasks.py`) | Plain Equivalent |
| --- | --- | --- |
| Format, lint & strict typecheck | `python3 scripts/tasks.py lint` | `ruff format --check`, `ruff check`, `mypy app`, `npm run lint`, `npm run typecheck` |
| Full test suite + coverage + contrast | `python3 scripts/tasks.py test` | `pytest -c backend/pyproject.toml --cov=app`, `scripts/check_contrast.py`, `npm run test:coverage` |
| Security & secret/hygiene audit | `python3 scripts/tasks.py security` | `bandit`, `pip-audit`, `npm audit`, `scripts/secret_scan.py` |
| Performance benchmark | `python3 scripts/tasks.py benchmark` | `.venv/Scripts/python.exe scripts/benchmark.py` |
| Real Chromium Playwright axe E2E | *(run against live server)* | `cd frontend && npx playwright test` (with `MEDFLOW_E2E_PASSWORD` set) |
| Clean caches, build & DB artefacts | `python3 scripts/tasks.py clean` | Removes `__pycache__`, `.coverage`, caches, `frontend/dist`, local `data/*.db*` |

---

## Canonical Demo Scenario Walkthrough (Facilities A / B / C)

After signing in as `officer_1`, navigate to **Demo Scenario (`/demo`)**, which reproduces the problem statement verbatim at persisted simulation date **`2026-06-30`**:

| Medicine | Facility A | Facility B | Facility C | Initial Problem Condition |
| --- | ---: | ---: | ---: | --- |
| **Medicine X** | **5** (`~4.0d`, CRITICAL) | **100** (surplus + expiring batch) | **20** | Facility A runs out in ~4 days while Facility B holds excess stock expiring unused |
| **Medicine Y** | **80** (surplus) | **10** (CRITICAL) | **15** | Facility B at risk while Facility A holds surplus |
| **Medicine Z** | **20** | **15** (CRITICAL) | **120** (surplus) | Facility B at risk while Facility C holds surplus |

1. Click **Run Redistribution Optimizer (Demo)** -> generates constrained transfer proposals including **Facility B -> Facility A: 17 units of Medicine X** (batch `DEMO-B-X-01`, `27.7 km`, ETA `0.7 h`), reducing Facility A's stockout probability from `100.0% -> 0.0%` while rescuing `17` expiring units (`$42.50`) and keeping Facility B above its safety stock.
2. Click **Approve Transfer** -> re-validates all 7 hard constraints against live DB state, reserves batch stock (`Facility B: 100 -> 83`), increments realised KPIs (`Wastage Avoided: 17 units`, `Stockouts Prevented: 1`), and records an append-only audit entry.
3. Click **Simulate Completion** -> delivers stock to Facility A (`5 -> 22`, moving from `4.0 days Critical` to `17.4 days Medium`), reducing Demo Medicines at Risk (`3 -> 2`).
4. Click **Reset Demo Scenario** -> deterministically restores the canonical initial A/B/C inventory.

---

## Core Algorithms & Pipeline

All intelligence runs locally in a strict 7-stage deterministic pipeline anchored to `simulation_metadata.as_of_date` (never the wall clock):

1. **Input Validation** (`backend/app/domain/validation.py`): Rejects negative values, duplicates, impossible dates, and unknown IDs; flags missing days and `< 7`-day history (`UNKNOWN` risk unless usable stock is `0 -> CRITICAL`).
2. **Demand Forecasting** (`forecast_models.py`, `forecasting.py`):
   - **Batch-vectorised damped-trend additive Holt-Winters** (`period=7`, `phi=0.90`) for continuous series (`>= 28` days), imputing missing days via same-weekday median.
   - **Croston-SBA** for intermittent demand (`>= 40%` zero days, skipping `NaN` missing days cleanly).
   - **EWMA** fallback for short history (`7–27` days).
   - Empirical residual bootstrap produces `P10 / P50 / P90` daily demand bands across a unified **60-day analysis horizon**.
3. **FEFO Depletion & Stockout Risk** (`fefo_helpers.py`, `depletion.py`): Depletes **usable non-expired batches only** in FEFO order; runs seeded vectorised 500-trial Monte Carlo simulation for stockout probability before supplier replenishment; reports right-censored `"No stockout within 60-day horizon"` when stock survives 60 days.
4. **Expiry Intelligence** (`expiry.py`): Projects FEFO consumption per batch before expiry date, quantifies avoidable wastage in units & USD cost, and recommends `PRIORITISE_USE`, `REDISTRIBUTE`, `REDUCE_NEXT_ORDER`, or `FLAG_FOR_APPROVED_DISPOSAL`.
5. **Smart Redistribution** (`redistribution_constraints.py`, `redistribution.py`): Urgency-ranked greedy allocator (`O(M * D * R * B)`) chosen for full explainability, exact batch-level FEFO attribution, and deterministic runtime. Enforces all **7 hard constraints** (donor safety stock retention, conservative `P10` stockout time + `0.5`-day dispatch buffer >= transit time, `>= 14` days shelf life on arrival + receiver consumption before expiry, vehicle capacity, `<= 250 km` road distance, cold-chain compatibility, and zero double-allocation) both at generation time and live on approval/completion (`409 Conflict` if invalidated).
6. **Intelligent Procurement** (`procurement.py`): Runs **post-redistribution**, computing unified safety stock $\text{SS} = z \sqrt{\mu_L \sigma_d^2 + \mu_d^2 \sigma_L^2}$ ($z = 1.645$), net available supply (usable + on-order + approved inbound transfers - approved outbound transfers), reorder points, MOQ/pack-size rounding, and order-by dates.
7. **Deterministic Explainability & KPIs** (`explainer.py`, `insights_kpi.py`): Generates structured plain-English rationale, exact numeric evidence, model assumptions, and data-quality flags directly from computed figures, while strictly separating **Approved/Completed** KPIs from **Potential (Proposed)** KPIs.

---

## Measured Verification Results (Clean-Clone Verified)

| Check | Measured Result |
| --- | --- |
| Backend Tests & Coverage (`pytest --cov=app`) | **26/26 passed**, **91.13% total branch+statement coverage** (`app/domain/`: 86.8%–100%) |
| Frontend Tests & Coverage (`vitest run --coverage`) | **14/14 passed**, **81.33% statements / 82.93% lines** (`98.76%` on `src/components/`), **0 axe violations** across all 9 views |
| Real Chromium Playwright Axe (`npx playwright test`) | **1/1 passed** (`15.3 s`), **0 WCAG 2.2 AA violations** (including `color-contrast`), **0 CSP/console errors**, `320px` reflow PASS |
| WCAG 2.2 AA Static Token Contrast (`check_contrast.py`) | **19/19 PASS** (`4.76:1` to `17.74:1`) |
| Static & Dependency Security (`bandit`, `pip-audit`, `npm audit`, `secret_scan.py`) | **0 Bandit issues**, **0 Python CVEs**, **0 npm vulnerabilities**, **0 secret/artefact leaks** |
| Analytics & API Benchmark (`benchmark.py`, 280 active pairs) | Full cold recompute: **2.150 s median** (`1.877–2.474 s`, target `< 5.0 s`); Cached `/api/v1/dashboard` (100 reqs): **5.88 ms p95** (target `< 300 ms`) |

---

## Scope Boundaries & Documentation Index

- **Explicitly cut P2 stretch items** (to focus depth on P0 + P1 + security/a11y hardening): CSV import/export, What-If scenario workbench, and Docker/docker-compose.
- **Project Documentation:**
  - [PLAN.md](PLAN.md) — Architecture, data model, API surface, algorithms, and approved amendments
  - [ASSUMPTIONS.md](ASSUMPTIONS.md) — Domain, statistical, operational, and scope assumptions
  - [SECURITY.md](SECURITY.md) — STRIDE threat model, OWASP Top 10 / API Top 10 mapping, honest limitations
  - [ACCESSIBILITY.md](ACCESSIBILITY.md) — Automated + manual WCAG 2.2 AA methodology, contrast matrix, checklist
  - [TRACEABILITY.md](TRACEABILITY.md) — 1:1 requirement-to-code-to-test-to-UI mapping
  - [REVIEW_LOG.md](REVIEW_LOG.md) — Phase-by-phase executed commands, results, and root-cause fixes
  - [FINAL_REVIEW.md](FINAL_REVIEW.md) — Hostile external audit across all 6 evaluation criteria
