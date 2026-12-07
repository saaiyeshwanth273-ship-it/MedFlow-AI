# PLAN.md — MedFlow AI (Medicine Supply Intelligence Platform)

## 1. Executive Summary & Scope

**MedFlow AI** is an offline-capable, deterministic, explainable Medicine Supply Intelligence Platform built on simulated data. It prevents medicine stockouts and expiry wastage before they happen by forecasting daily demand, simulating First-Expiry-First-Out (FEFO) stock depletion, flagging at-risk batches, recommending constrained inter-facility stock redistributions, planning post-redistribution procurement, and explaining every recommendation using verifiable computed evidence.

### Scope Boundaries (Final Approved Scope: P0 + P1 + Hardening)
- **In Scope**:
  - **P0**: Deterministic simulated data (10 facilities x 30 medicines + canonical A/B/C Demo Scenario), persisted simulation clock (`as_of_date`), strict data validation, Predictive Stockout Intelligence, Medicine Expiry Intelligence, Smart Redistribution with re-validated proposal lifecycle, AI Decision Intelligence (structured evidence + before/after risk), core security/RBAC/CSRF/audit/concurrency controls.
  - **P1**: Post-redistribution Procurement Planning, all 9 WCAG 2.2 AA React/TypeScript views served directly from FastAPI, full automated + manual accessibility verification (vitest-axe + token-contrast checker + Playwright axe + keyboard walkthrough).
  - **Hardening**: Full transitive dependency lockfiles, `scripts/tasks.py` cross-platform runner (+ thin `Makefile` wrapper), forecast backtesting & interval-coverage tests, frontend coverage, `scripts/benchmark.py`, `scripts/secret_scan.py` (with local uncommitted privacy denylist + build-artefact/git-metadata checks), GitHub Actions CI, and the Hostile External Final Review Protocol.
- **Explicitly Cut (Out of Scope by Decision)**:
  - CSV import/export, What-If simulation, and `docker-compose` (P2 items removed so P0 + P1 + hardening reach production-grade quality without scope bloat; a standalone multi-stage `Dockerfile` + `scripts/cloudrun_entrypoint.py` was later added on explicit user request solely for Google Cloud Run deployment).

### Non-Negotiable Constraints
- **Simulated data only**: Zero patient data (no PHI/PII of patients in any table, schema, API payload, log, or UI view).
- **Deterministic simulation date**: A persisted `as_of_date` is stored per scenario at seed time (`simulation_metadata.as_of_date`). Analytical code NEVER reads the wall clock (`date.today()` / `datetime.now()`). Wall clock is used solely for auth JWT `exp`/`iat`, audit timestamps, lockout expiry, and row audit timestamps.
- **Human-in-the-loop governance**: No physical actions or real external integrations. Proposals follow `PROPOSED -> APPROVED/REJECTED/EXPIRED -> COMPLETED (simulated)` and are approved/rejected/completed only by authorized `supply_officer` users.
- **Privacy & repository hygiene**: Zero personal names, emails, OS usernames, or local filesystem paths in any tracked file or git config. Repo-local git commits use a placeholder author (`MedFlow Maintainer <maintainer@medflow.example>`).

### Phased Delivery Order (Thin Slice First)
| Phase | Focus | Gate Before Next Phase |
|---|---|---|
| **Phase 0** | Repo hygiene, `.gitignore`, `.env.example`, `scripts/tasks.py` + thin `Makefile`, verified pinned transitive lockfiles (Python + npm), SQLite schema + `simulation_metadata` + indexes + append-only audit triggers, auth/RBAC/CSRF/security middleware | `ruff`, `mypy`, `pytest` foundation smoke green; logged in `REVIEW_LOG.md` |
| **Phase 1A (Thin E2E Slice)** | `seed` (Demo A/B/C) -> vectorised damped Holt-Winters/Croston-SBA/EWMA -> FEFO depletion -> expiry -> redistribution -> explainer -> golden A/B/C E2E test | Golden A/B/C test green end-to-end before broadening |
| **Phase 1B (Full P0 + Benchmark Gate)** | Full 10x30 main network seed, data validator (`UNKNOWN` risk & missing-day rules), full P0 REST APIs (dedupe generate, constraint re-validation on approve/complete, proposal expiry, system vs human requester), unit + Hypothesis property + backtest vs naive + interval coverage + negative security + concurrency race tests, **Phase 1 benchmark gate** | All P0 tests green, `domain/` coverage >= 90%, measured recompute `< 5 s` & cached dashboard p95 `< 300 ms` logged in `REVIEW_LOG.md` |
| **Phase 2 (P1 Procurement + Accessible UI)** | P1-4 post-redistribution procurement engine + API, all 9 WCAG 2.2 AA React/TS views (zero inline styles, hand-built accessible SVG charts + text summaries + data table alternatives), FastAPI static SPA serving, `eslint` + `tsc --noEmit` + `vitest` (with coverage) + `vitest-axe` | Frontend lint, typecheck, coverage, and all 9 `vitest-axe` suites green |
| **Phase 3 (Hardening & CI)** | `scripts/check_contrast.py` (WCAG token contrast), Playwright + `@axe-core/playwright` live browser a11y + contrast check, `scripts/secret_scan.py` (local denylist + `.pyc`/`.coverage`/cache/git-metadata checks), `.github/workflows/ci.yml`, `README.md` (Makefile + plain commands) | Contrast check, Playwright axe, bandit, pip-audit, npm audit, secret scan green |
| **Phase 4 (Hostile External Final Review)** | Clean-clone run, 6-criteria audit (>= 8/10 each), red-team attack pass, live `/browser` walkthrough & manual keyboard checklist, code smell pass (files <= 300 lines, functions <= 40 lines, zero TODO/dead code), artefact cleanup, final docs (`ASSUMPTIONS.md`, `SECURITY.md`, `ACCESSIBILITY.md`, `TRACEABILITY.md`, `FINAL_REVIEW.md`) | Zero P0/P1 findings remaining; clean submission tree |

---

## 2. Tech Stack, Task Runner & Lockfile Strategy

### Verified Local Toolchain
- **Python**: `3.14.6` (invoked via `python3`, satisfies `3.11+`)
- **Node.js / npm**: `v26.13.0` / `11.20.0`
- **Git**: `2.56.0`
- **GNU `make`**: Not installed on this host.

### Cross-Platform Task Runner
- **`scripts/tasks.py`** (Python stdlib only) is the real, tested cross-platform task runner supporting: `setup`, `seed`, `build-frontend`, `run`, `test`, `lint`, `security`, `benchmark`, `clean`.
- **`Makefile`** is a thin wrapper delegating every target to `scripts/tasks.py` and explicitly labelled in its header and `README.md` as **untested on this host because GNU `make` is not installed locally**. `README.md` documents both `make <target>` and plain `python3 scripts/tasks.py <target>` / direct commands for Windows, macOS, and Linux.

### Stack & Lockfiles
- **Backend**: Python 3.11+, FastAPI, Pydantic v2 (`extra="forbid"`), SQLAlchemy 2.x, SQLite (`WAL` mode, `foreign_keys=ON`, `busy_timeout`), `numpy`, `pandas`, `scipy`, `argon2-cffi`, `PyJWT` (strict `HS256` allow-list), `uvicorn`.
  - *Full transitive Python lockfiles*: Verify whether `pip-tools` (`pip-compile`) or `uv` is available via `pip index versions` before choosing; compile top-level `backend/requirements.in` and `backend/requirements-dev.in` into fully pinned transitive `backend/requirements.txt` and `backend/requirements-dev.txt` (every transitive dependency pinned with exact `==`).
- **Frontend**: React + TypeScript (`strict: true`) + Vite, React Router (`React.lazy` route code-splitting), **hand-built accessible SVG charts** (zero inline `style="..."` attributes; SVG geometric attributes + CSS classes + paired text summary and sortable data table alternative), `frontend/package-lock.json` committed for full npm lockfile reproducibility.
- **Tooling**: `ruff`, `mypy` (`--strict` on `backend/app/domain/`), `pytest`, `pytest-cov`, `hypothesis`, `httpx`, `bandit`, `pip-audit`, `eslint` (`typescript-eslint`, `eslint-plugin-jsx-a11y`), `vitest`, `@vitest/coverage-v8`, `@testing-library/react`, `vitest-axe`, `playwright` + `@axe-core/playwright`, `npm audit`, `scripts/check_contrast.py`, `scripts/secret_scan.py`.

---

## 3. Architecture

Strict unidirectional layering. `backend/app/domain/` is pure computation: zero DB/HTTP/filesystem imports, zero wall-clock reads (takes explicit `as_of_date`), and explicit seeded `np.random.Generator` instances.

```mermaid
flowchart TD
    SPA["Built React + TypeScript SPA (frontend/dist, zero inline styles)"]
    MW["FastAPI Middleware: Strict CSP & Security Headers, Body Limit, Rate Limit, Correlation ID, CORS"]
    STATIC["FastAPI Static Assets + SPA Fallback (Single Origin)"]
    API["API Layer (backend/app/api): DB-Backed Auth + token_version, CSRF, RBAC/BOLA, Pydantic v2"]
    SVC["Services Layer (backend/app/services): Transactions, Re-Validation, Analytics Cache, Audit"]
    DOM["Pure Domain Layer (backend/app/domain, mypy --strict): Vectorised Forecast, FEFO, Expiry, Redistribution, Procurement, Explainer"]
    REPO["Repositories Layer (backend/app/repositories): Parameterised SQLAlchemy 2.x, Eager Loading, Optimistic Locks"]
    DB["SQLite DB (WAL Mode, simulation_metadata, Indexed FKs, Append-Only Audit Triggers)"]

    SPA -->|"Same-Origin httpOnly JWT Cookie + X-CSRF-Token"| MW
    MW --> STATIC
    MW --> API
    API --> SVC
    SVC --> DOM
    SVC --> REPO
    REPO --> DB
```

### Key Architectural & Security Controls
1. **Single-Origin Serving & Production Hardening**:
   - FastAPI serves the built Vite frontend (`frontend/dist`) at `/` and `/assets` with SPA fallback for client routes, so the entire app runs via one offline command with same-origin `httpOnly` + `SameSite=Strict` cookies.
   - OpenAPI endpoints (`/docs`, `/redoc`, `/openapi.json`) are **disabled when `APP_ENV=production`** (enabled only when `APP_ENV=development`).
   - Strict CSP header with **no inline styles or scripts**: `default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'`. Zero inline `style={{...}}` in React components.
2. **DB-Backed Per-Request Auth, Timing Defence & Composite Lockout**:
   - Passwords hashed with `argon2id` (`argon2-cffi`). Unknown usernames on `/api/v1/auth/login` verify against a constant precomputed dummy argon2id hash so timing does not leak account existence.
   - Short-lived HS256 JWT (`30 min` TTL, explicit `algorithms=["HS256"]`, `iss`, `aud`, `exp`, `iat`, `sub`, `role`, `tv`) stored only in `httpOnly`, `SameSite=Strict` cookie (`Secure` outside dev). Never in `localStorage`.
   - Every authenticated request loads the `User` row from SQLite and checks `user.is_active`, `user.role != "system"`, and `user.token_version == payload["tv"]`. Logout increments `user.token_version`, revoking tokens server-side immediately.
   - Login lockout is keyed on **`(normalized_username, client_ip)`** (preventing remote account-lockout DoS against legitimate users), paired with a higher-threshold per-IP brute-force limiter across usernames.
   - Double-submit CSRF cookie (`csrf_token`) + `X-CSRF-Token` header verified via constant-time `hmac.compare_digest` on all state-changing routes (except login).
3. **RBAC, BOLA/IDOR & System vs Human Self-Approval Policy**:
   - Default-deny authentication on all `/api/v1/*` routes except `/api/v1/health` and `/api/v1/auth/login`.
   - `viewer`: read-only analytics & demo scenario; denied all mutations and audit logs.
   - `facility_manager`: scoped to assigned `facility_id`; can read network coordination views and create human transfer/procurement proposals ONLY for their own `facility_id` (other facilities -> `403` BOLA/IDOR denied + audited); cannot approve/reject/complete proposals or read audit logs.
   - `supply_officer`: network-wide visibility, sole authority to `APPROVE`/`REJECT`/`COMPLETE` proposals, reset demo, and view Audit Logs.
   - **System vs Human Requesters**:
     - Optimizer-generated proposals are attributed to the dedicated non-login system actor `system_optimizer` (`proposal_source="OPTIMIZER"`, `is_active=False`, `role="system"`). Any `supply_officer` may approve or reject them.
     - Human-created proposals (`proposal_source="HUMAN"`, `requested_by_user_id=creator.id`) strictly enforce separation of duties: if `proposal.requested_by_user_id == current_user.id`, approve/reject returns `403 Forbidden` and logs an audit entry.
4. **Live Re-Validation, Deduplication, Expiry & Optimistic Locking**:
   - Repeated `POST /api/v1/redistribution/generate` calls deduplicate against existing active (`PROPOSED`/`APPROVED`) proposals for the same `(scenario_key, from_facility_id, to_facility_id, medicine_id, batch_id)`.
   - Proposals carry `expires_on_date` (anchored to `simulation_metadata.as_of_date`). Expired `PROPOSED` records transition to `EXPIRED` and cannot be approved.
   - Both `APPROVE` and `COMPLETE` run inside SQLite `BEGIN IMMEDIATE` transactions with integer `version` optimistic locking on proposals and `stock_batches`, and **re-validate ALL 7 hard redistribution constraints against current DB state** before committing. Any constraint failure, expiry, or stale version returns **`409 Conflict`**.
5. **Code Quality Guardrails**:
   - Files target `<= 300` lines; functions target `<= 40` lines; typed central config (`backend/app/core/config.py`, `backend/app/domain/config.py`); zero magic numbers, TODOs, dead code, or hardcoded secrets.

---

## 4. Folder Layout

```text
.
├── README.md
├── PLAN.md
├── ASSUMPTIONS.md
├── SECURITY.md
├── ACCESSIBILITY.md
├── TRACEABILITY.md
├── REVIEW_LOG.md
├── FINAL_REVIEW.md
├── .env.example
├── .gitignore                        # excludes .venv, node_modules, .env, *.db, .local-privacy-denylist.txt, caches, build artefacts
├── Makefile                          # thin wrapper delegating to scripts/tasks.py (labelled untested on hosts without make)
├── .github/
│   └── workflows/
│       └── ci.yml
├── backend/
│   ├── pyproject.toml                # ruff, mypy, pytest, pytest-cov config
│   ├── requirements.in               # top-level runtime deps
│   ├── requirements-dev.in           # top-level dev/test/security deps
│   ├── requirements.txt              # full pinned transitive runtime lockfile
│   ├── requirements-dev.txt          # full pinned transitive dev lockfile
│   └── app/
│       ├── main.py                   # FastAPI factory, middleware, SPA static serving, prod /docs disable
│       ├── core/
│       │   ├── config.py             # env settings, fail-fast secret checks
│       │   ├── security.py           # argon2id + dummy hash, HS256 JWT + tv, CSRF
│       │   ├── rate_limit.py         # global IP + composite (username, IP) login lockout
│       │   ├── exceptions.py         # typed domain/API exceptions -> safe client errors
│       │   ├── logging.py            # structured JSON logs + correlation IDs
│       │   └── cache.py              # (scenario_key, data_version) cache with explicit invalidation
│       ├── db/
│       │   ├── base.py               # DeclarativeBase + append-only SQLite audit triggers
│       │   ├── session.py            # SQLite engine (WAL, FKs, busy_timeout)
│       │   └── models/
│       │       ├── __init__.py
│       │       ├── users.py          # User (token_version, role incl. system), AuditLog
│       │       ├── inventory.py      # SimulationMetadata, Facility, Medicine, StockBatch, ConsumptionRecord, LeadTime, Distance
│       │       └── proposals.py      # TransferProposal (proposal_source, expires_on_date, version), ProcurementProposal
│       ├── schemas/                  # strict Pydantic v2 (extra="forbid"), separate req/resp models
│       │   ├── common.py
│       │   ├── auth.py
│       │   ├── analytics.py
│       │   ├── redistribution.py
│       │   ├── procurement.py
│       │   └── audit.py
│       ├── domain/                   # PURE LOGIC, zero I/O, no wall clock, mypy --strict
│       │   ├── config.py             # unified horizons, safety-stock z-scores, risk thresholds, buffers
│       │   ├── types.py              # frozen dataclasses & enums (incl. UNKNOWN risk, censored DTS)
│       │   ├── validation.py         # input integrity & missing-day/insufficient-history checks
│       │   ├── forecasting.py        # batch-vectorised damped Holt-Winters, Croston-SBA, EWMA, bootstrap
│       │   ├── depletion.py          # usable-only FEFO depletion, vectorised MC, right-censored DTS, risk tiers
│       │   ├── expiry.py             # batch FEFO consumption before expiry, wastage units/cost, actions
│       │   ├── redistribution.py     # unified-SS surplus, P10+buffer transit feasibility, 7 hard constraints, re-validator
│       │   ├── procurement.py        # post-redistribution ROP (unified SS), pack/MOQ, shelf/storage caps
│       │   ├── explainer.py          # EvidenceBundle + before/after risk simulation + deterministic templates
│       │   └── simulator.py          # deterministic main (10x30) + canonical Demo (A/B/C x X/Y/Z) generator
│       ├── repositories/
│       │   ├── user_repo.py
│       │   ├── inventory_repo.py     # batch-fetched queries (zero N+1), SimulationMetadata access
│       │   ├── proposal_repo.py      # dedupe, expiry sweep, BEGIN IMMEDIATE optimistic-lock transitions
│       │   └── audit_repo.py         # append-only writes & paginated queries
│       ├── services/
│       │   ├── auth_service.py
│       │   ├── analytics_service.py  # strict 7-stage pipeline + KPI aggregation + cache
│       │   ├── redistribution_service.py
│       │   ├── procurement_service.py
│       │   ├── demo_service.py
│       │   └── audit_service.py
│       └── api/
│           ├── deps.py               # DB-backed auth + tv check, CSRF, RBAC, BOLA helpers
│           ├── router.py
│           └── routes/
│               ├── health.py
│               ├── auth.py
│               ├── dashboard.py
│               ├── stockout.py
│               ├── expiry.py
│               ├── redistribution.py
│               ├── procurement.py
│               ├── insights.py
│               ├── demo.py
│               └── audit.py
├── frontend/
│   ├── index.html                    # lang="en"
│   ├── package.json
│   ├── package-lock.json
│   ├── tsconfig.json                 # strict: true
│   ├── vite.config.ts                # build + vitest + v8 coverage config
│   ├── playwright.config.ts          # real-browser axe + contrast checks
│   ├── eslint.config.js              # typescript-eslint + jsx-a11y
│   └── src/
│       ├── main.tsx
│       ├── App.tsx                   # React.lazy routes + landmarks
│       ├── styles/
│       │   ├── tokens.css            # contrast-checked palette, typography, reduced-motion
│       │   ├── global.css
│       │   └── components.css
│       ├── api/
│       │   ├── client.ts             # credentials: include, X-CSRF-Token, typed errors
│       │   └── types.ts
│       ├── context/
│       │   ├── AuthContext.tsx
│       │   └── LiveAnnouncerContext.tsx
│       ├── hooks/
│       │   ├── useDebouncedValue.ts
│       │   ├── useFocusTrap.ts
│       │   └── useDocumentTitle.ts
│       ├── components/
│       │   ├── Layout.tsx            # skip link, header, nav, main
│       │   ├── RiskBadge.tsx         # icon + text + colour (incl. UNKNOWN)
│       │   ├── KpiCard.tsx
│       │   ├── AccessibleTable.tsx   # caption, th scope, aria-sort
│       │   ├── AccessibleDialog.tsx  # focus trap + Escape + focus restore
│       │   ├── ProjectionChart.tsx   # accessible SVG (zero inline style) + summary + data table toggle
│       │   ├── EvidencePanel.tsx
│       │   ├── Pagination.tsx
│       │   └── StatusBanner.tsx      # ARIA live region
│       ├── pages/                    # 9 lazy-loaded views
│       │   ├── LoginPage.tsx
│       │   ├── DashboardPage.tsx
│       │   ├── StockoutRiskPage.tsx
│       │   ├── ExpiryPage.tsx
│       │   ├── RedistributionPage.tsx
│       │   ├── ProcurementPage.tsx
│       │   ├── InsightsPage.tsx
│       │   ├── DemoScenarioPage.tsx
│       │   └── AuditLogPage.tsx
│       └── test/
│           ├── setup.ts
│           ├── *.test.tsx            # Testing Library + vitest-axe per view
│           └── e2e/
│               └── a11y.spec.ts      # Playwright + @axe-core/playwright real-browser checks
├── scripts/
│   ├── tasks.py                      # cross-platform task runner
│   ├── seed.py                       # reproducible main + demo seed with persisted as_of_date
│   ├── benchmark.py                  # Phase 1 & final measured performance benchmarks
│   ├── check_contrast.py             # WCAG 2.2 AA contrast verifier for tokens.css
│   └── secret_scan.py                # secrets, uncommitted denylist, build artefact & git metadata scanner
└── tests/
    ├── conftest.py
    ├── unit/
    ├── property/
    ├── integration/
    └── e2e/
```

---

## 5. Data Model

Zero patient data exists in any table. All foreign keys and query columns are explicitly indexed.

```mermaid
erDiagram
    SIMULATION_METADATA ||--o{ FACILITIES : anchors_as_of_date
    FACILITIES ||--o{ USERS : "scoped_to (nullable)"
    FACILITIES ||--o{ STOCK_BATCHES : holds
    MEDICINES ||--o{ STOCK_BATCHES : stocked_as
    FACILITIES ||--o{ CONSUMPTION_RECORDS : records
    MEDICINES ||--o{ CONSUMPTION_RECORDS : consumed_in
    FACILITIES ||--o{ SUPPLIER_LEAD_TIMES : receives
    MEDICINES ||--o{ SUPPLIER_LEAD_TIMES : supplied_with
    FACILITIES ||--o{ FACILITY_DISTANCES : origin
    FACILITIES ||--o{ TRANSFER_PROPOSALS : donates_or_receives
    STOCK_BATCHES ||--o{ TRANSFER_PROPOSALS : allocated_from
    MEDICINES ||--o{ TRANSFER_PROPOSALS : transfers
    FACILITIES ||--o{ PROCUREMENT_PROPOSALS : orders_for
    MEDICINES ||--o{ PROCUREMENT_PROPOSALS : procures
    USERS ||--o{ TRANSFER_PROPOSALS : requests_or_decides
    USERS ||--o{ PROCUREMENT_PROPOSALS : requests_or_decides
    USERS ||--o{ AUDIT_LOGS : performs
```

### Tables, Constraints & Indexes

| Table | Key Columns | Constraints & Indexes |
|---|---|---|
| `simulation_metadata` | `scenario_key` (PK: `main`/`demo`), `as_of_date` (`DATE`), `seed_value`, `data_version`, `seeded_at_utc` | Authoritative simulation date for all analytics; `data_version` incremented on every mutation to invalidate cache |
| `users` | `id`, `username`, `password_hash`, `role` (`viewer`/`facility_manager`/`supply_officer`/`system`), `facility_id` (FK nullable), `is_active`, `token_version`, `created_at` | `UNIQUE(username)`, `IX(facility_id)`; `system_optimizer` has `role='system', is_active=False` |
| `facilities` | `id`, `scenario_key`, `code`, `name`, `facility_type` (`DISTRICT_HOSPITAL`/`CHC`/`PHC`), `latitude`, `longitude`, `storage_capacity_units`, `has_cold_chain`, `vehicle_capacity_units` | `UNIQUE(scenario_key, code)`, `IX(scenario_key)`, `CHECK(storage_capacity_units > 0 AND vehicle_capacity_units > 0)` |
| `medicines` | `id`, `code`, `generic_name`, `unit`, `pack_size`, `moq`, `shelf_life_days`, `requires_cold_chain`, `unit_cost`, `criticality` (`VITAL`/`ESSENTIAL`/`NECESSARY`) | `UNIQUE(code)`, `CHECK(pack_size > 0 AND moq > 0 AND shelf_life_days > 0 AND unit_cost >= 0)` |
| `stock_batches` | `id`, `scenario_key`, `batch_code`, `facility_id` (FK), `medicine_id` (FK), `quantity_on_hand`, `reserved_quantity`, `expiry_date`, `received_date`, `version` | `UNIQUE(scenario_key, facility_id, medicine_id, batch_code)`, `IX(scenario_key, facility_id, medicine_id, expiry_date)`, `CHECK(quantity_on_hand >= 0 AND reserved_quantity >= 0 AND reserved_quantity <= quantity_on_hand AND expiry_date >= received_date)` |
| `consumption_records` | `id`, `scenario_key`, `facility_id` (FK), `medicine_id` (FK), `consumption_date`, `quantity_consumed` | `UNIQUE(scenario_key, facility_id, medicine_id, consumption_date)`, `IX(scenario_key, facility_id, medicine_id, consumption_date)`, `CHECK(quantity_consumed >= 0)` |
| `supplier_lead_times` | `id`, `scenario_key`, `facility_id` (FK), `medicine_id` (FK), `mean_lead_time_days`, `std_lead_time_days`, `on_order_quantity`, `expected_delivery_date` | `UNIQUE(scenario_key, facility_id, medicine_id)`, `CHECK(mean_lead_time_days > 0 AND std_lead_time_days >= 0 AND on_order_quantity >= 0)` |
| `facility_distances` | `id`, `scenario_key`, `from_facility_id` (FK), `to_facility_id` (FK), `distance_km`, `transit_hours` | `UNIQUE(scenario_key, from_facility_id, to_facility_id)`, `CHECK(distance_km >= 0 AND transit_hours >= 0)` |
| `transfer_proposals` | `id`, `scenario_key`, `from_facility_id` (FK), `to_facility_id` (FK), `medicine_id` (FK), `batch_id` (FK), `quantity`, `distance_km`, `eta_hours`, `remaining_shelf_life_on_arrival_days`, `estimated_cost`, `risk_before`, `risk_after`, `expiry_units_rescued`, `status` (`PROPOSED`/`APPROVED`/`REJECTED`/`COMPLETED`/`EXPIRED`), `proposal_source` (`OPTIMIZER`/`HUMAN`), `expires_on_date`, `requested_by_user_id` (FK), `decided_by_user_id` (FK nullable), `decision_note`, `explanation_json`, `version`, `created_at`, `updated_at` | `IX(scenario_key, status)`, `IX(from_facility_id)`, `IX(to_facility_id)`, `IX(batch_id)`, `CHECK(quantity > 0 AND from_facility_id != to_facility_id)` |
| `procurement_proposals` | `id`, `scenario_key`, `facility_id` (FK), `medicine_id` (FK), `recommended_quantity`, `reorder_point`, `target_stock_level`, `order_by_date`, `urgency`, `estimated_cost`, `status` (`PROPOSED`/`APPROVED`/`REJECTED`/`EXPIRED`), `proposal_source` (`OPTIMIZER`/`HUMAN`), `expires_on_date`, `requested_by_user_id` (FK), `decided_by_user_id` (FK nullable), `decision_note`, `explanation_json`, `version`, `created_at`, `updated_at` | `IX(scenario_key, status)`, `IX(facility_id, medicine_id)`, `CHECK(recommended_quantity > 0)` |
| `audit_logs` | `id`, `timestamp_utc`, `correlation_id`, `actor_user_id` (FK nullable), `actor_username`, `actor_role`, `action`, `resource_type`, `resource_id`, `outcome`, `detail_json` | `IX(timestamp_utc)`, `IX(action, outcome)`, `IX(actor_user_id)`. **SQLite `BEFORE UPDATE` and `BEFORE DELETE` triggers enforce append-only immutability.** |

### Simulated Datasets (`scripts/seed.py`, Fixed Seed `42`, Fixed `as_of_date = 2026-06-30`)
1. **Main Network (`scenario_key="main"`)**: 10 fictional facilities (2 District Hospitals, 4 CHCs, 4 PHCs), 30 essential generic medicines, 180 days of daily consumption (`2026-01-02..2026-06-30`) covering weekly seasonality, damped trends, noise, spikes, intermittent demand (`>= 40%` zeros), controlled missing days, and deliberate `< 7`-day series (exercising `UNKNOWN` risk state), multi-batch inventory (expired, near-expiry, healthy), variable lead times, on-order stock, and `haversine * 1.3` road distance matrix at `40 km/h`.
2. **Canonical Demo Scenario (`scenario_key="demo"`)**: Exact problem statement setup — Facilities **A**, **B**, **C** and Medicines **X**, **Y**, **Z** with exact usable stock:
   - **X**: A=`5`, B=`100`, C=`20`
   - **Y**: A=`80`, B=`10`, C=`15`
   - **Z**: A=`20`, B=`15`, C=`120`
   - Calibrated so Facility A consumes Medicine X at ~1.25 units/day (stockout in **~4 days** vs 10-day lead time -> `CRITICAL`), while Facility B holds 100 units (60-unit batch expiring in 35 days at ~1.0 unit/day -> ~25 units expire unused without transfer).
3. **Seeded Users**: `system_optimizer` (inactive non-login), `supply_officer` (`officer_1`), secondary `supply_officer` (`officer_2` for demonstrating non-self-approval of human proposals), `facility_manager` (`manager_a`, scoped to Facility 1 / Facility A), and `viewer` (`viewer_1`). Passwords are read from optional env vars or generated randomly via `secrets.token_urlsafe` and printed once during seed — never hardcoded.

---

## 6. API List (`/api/v1`)

All endpoints except `/api/v1/health` and `/api/v1/auth/login` require DB-validated JWT authentication (default-deny). All mutating endpoints except login require a valid `X-CSRF-Token` header. All list endpoints paginate (`page`, `page_size` max 100).

| Method | Path | Allowed Roles | Purpose & Controls |
|---|---|---|---|
| `GET` | `/api/v1/health` | Public | Liveness probe (`{"status": "ok"}`) |
| `POST` | `/api/v1/auth/login` | Public | Composite `(username, IP)` lockout + per-IP brute-force limit; dummy argon2id verify on unknown user; sets `httpOnly` JWT + `csrf_token` cookies; audits |
| `POST` | `/api/v1/auth/logout` | Any auth | Increments `user.token_version` (server-side revocation); clears cookies; audits |
| `GET` | `/api/v1/auth/me` | Any auth | Current user profile + `as_of_date` metadata |
| `GET` | `/api/v1/facilities` | Any auth | Paginated facilities (`scenario=main\|demo`) |
| `GET` | `/api/v1/medicines` | Any auth | Paginated medicines |
| `GET` | `/api/v1/dashboard` | Any auth | Cached KPIs (medicines at risk, expiry risk, approved/completed vs proposed wastage avoided & stockouts prevented), risk breakdown, top actions |
| `GET` | `/api/v1/stockout-risk` | Any auth | Paginated, filterable (`facility_id`, `medicine_id`, `risk_level`), sortable stockout predictions (incl. censored flag & `UNKNOWN` state) |
| `GET` | `/api/v1/stockout-risk/{facility_id}/{medicine_id}/projection` | Any auth | Historical series + unified 60-day P10/P50/P90 demand & FEFO usable-stock projection + evidence |
| `GET` | `/api/v1/expiry-risk` | Any auth | Paginated batch-level FEFO expiry projections, units/cost at risk, recommended actions |
| `GET` | `/api/v1/redistribution/proposals` | Any auth | Paginated transfer proposal queue (sweeps expired proposals against `as_of_date`) |
| `POST` | `/api/v1/redistribution/generate` | `supply_officer`, `facility_manager` (own facility) | Runs optimizer, deduplicates against existing active proposals, creates `OPTIMIZER`-sourced proposals attributed to `system_optimizer` |
| `POST` | `/api/v1/redistribution/proposals` | `supply_officer`, `facility_manager` (own facility) | Creates a `HUMAN`-sourced transfer proposal (BOLA enforced; validated against all 7 hard constraints) |
| `POST` | `/api/v1/redistribution/proposals/{id}/approve` | `supply_officer` ONLY | Blocks self-approval on `HUMAN` proposals (`403`); checks not expired & **re-validates all 7 hard constraints on current DB state** (`409` on failure); optimistic-lock transaction reserves donor batch units; audits |
| `POST` | `/api/v1/redistribution/proposals/{id}/reject` | `supply_officer` ONLY | Blocks self-approval on `HUMAN` proposals (`403`); optimistic-lock transition to `REJECTED` with required `decision_note`; audits |
| `POST` | `/api/v1/redistribution/proposals/{id}/complete` | `supply_officer` ONLY | Simulated completion of `APPROVED` proposal: **re-validates constraints on current DB state** (`409` on failure), moves reserved donor units to receiver batch atomically, increments `data_version`, audits |
| `GET` | `/api/v1/procurement/recommendations` | Any auth | Paginated post-redistribution procurement recommendations |
| `GET` | `/api/v1/procurement/proposals` | Any auth | Paginated persisted procurement proposals |
| `POST` | `/api/v1/procurement/proposals` | `supply_officer`, `facility_manager` (own facility) | Creates `HUMAN`-sourced procurement proposal (BOLA enforced) |
| `POST` | `/api/v1/procurement/proposals/{id}/approve` | `supply_officer` ONLY | Blocks self-approval on `HUMAN` proposals (`403`); checks not expired (`409`); optimistic lock updates simulated `on_order_quantity`, invalidates cache, audits |
| `POST` | `/api/v1/procurement/proposals/{id}/reject` | `supply_officer` ONLY | Blocks self-approval on `HUMAN` proposals (`403`); optimistic-lock rejection with reason; audits |
| `GET` | `/api/v1/insights` | Any auth | Paginated ranked decision insights with `EvidenceBundle`, before/after simulated risk, confidence, assumptions, data-quality warnings |
| `GET` | `/api/v1/demo/scenario` | Any auth | Live analysis of canonical A/B/C x X/Y/Z scenario anchored at demo `as_of_date` |
| `POST` | `/api/v1/demo/reset` | `supply_officer` ONLY | Resets `demo` scenario batches & proposals to canonical state; invalidates cache; audits |
| `GET` | `/api/v1/audit-logs` | `supply_officer` ONLY | Paginated, filterable append-only audit log |

---

## 7. Core Algorithms, Unified Formulas & Pipeline Order

### 7.1 Strict Deterministic Pipeline Order
Every full network analysis executes in this exact sequence anchored at `simulation_metadata.as_of_date`:
1. **Validate & Prepare**: Enforce non-negative quantities, valid date ordering, known IDs; build canonical daily date grid `[as_of_date - 179 .. as_of_date]`; compute missing-day counts and data-quality flags.
2. **Demand Forecasting**: Select model per series (`INSUFFICIENT_HISTORY` -> skip numeric forecast / flag `UNKNOWN`; intermittent -> Croston-SBA; seasonal `n >= 28` -> batch-vectorised Damped-Trend Additive Holt-Winters; short `7 <= n < 28` -> EWMA); generate `B = 500` seeded vectorised bootstrap trajectories over unified `ANALYSIS_HORIZON_DAYS = 60`.
3. **FEFO Depletion & Stockout Risk**: Exclude expired batches (`expiry_date <= as_of_date`) and `reserved_quantity`; simulate usable-only FEFO depletion over `ANALYSIS_HORIZON_DAYS = 60` across `M = 1000` seeded vectorised Monte Carlo trials (bootstrapped demand + truncated-normal lead time + scheduled `on_order_quantity`); report right-censored `"no stockout within horizon"` when stock survives past day 60; classify risk (`CRITICAL` / `HIGH` / `MEDIUM` / `LOW` / `UNKNOWN`).
4. **Expiry Intelligence**: Simulate deterministic P50 FEFO batch consumption over `EXPIRY_HORIZON_DAYS = 180`; compute per-batch `units_at_risk`, `cost_at_risk`, `days_to_expiry`, and action (`FLAG_FOR_DISPOSAL`, `REDISTRIBUTE`, `PRIORITISE_USE`, `REDUCE_NEXT_ORDER`, `NO_ACTION`).
5. **Smart Redistribution**: Compute donor surplus using the single unified safety-stock formula; match donors to shortage receivers enforcing all 7 hard constraints (including conservative `P10` days-to-stockout + dispatch buffer for transit feasibility).
6. **Post-Redistribution Procurement Planning**: Compute reorder points and order quantities using the exact same unified safety-stock formula **after** accounting for `usable_stock + on_order_quantity + approved_inbound_transfers`, rounded to MOQ/pack size and capped by shelf-life consumability and storage capacity.
7. **Decision Intelligence & KPI Aggregation**: Compute before/after simulated risk for every recommendation, assemble `EvidenceBundle` + deterministic narrative, and aggregate Dashboard KPIs.

### 7.2 Single Unified Safety-Stock Formula
Used identically in both **Smart Redistribution (donor surplus)** and **Procurement Planning (reorder point)**:
$$\text{SS} = z_{\text{service}} \cdot \sqrt{\mu_L \cdot \sigma_d^2 + \mu_d^2 \cdot \sigma_L^2}$$
where $\mu_d$ = P50 daily forecast demand, $\sigma_d$ = empirical daily demand residual standard deviation, $\mu_L$ = mean supplier lead time (days), $\sigma_L$ = supplier lead-time standard deviation (days), and $z_{\text{service}}$ = `1.645` (95% service level default; `2.054` / 98% for `VITAL` medicines).

### 7.3 Missing-Day Handling, Unified Horizons & `UNKNOWN` Risk State
- **Unified Forecast/Stockout Horizon**: `ANALYSIS_HORIZON_DAYS = 60`. Surplus lookahead horizon = `REDISTRIBUTION_HORIZON_DAYS = 14` (within the 60-day forecast). Expiry batch horizon = `EXPIRY_HORIZON_DAYS = 180` (using damped-trend stationary daily mean beyond day 60 so long-horizon projections never blow up).
- **Missing-Day Handling**:
  - Count missing calendar dates between `first_observed_date` and `as_of_date`.
  - If observed non-missing days `< 7` (`MIN_HISTORY_DAYS = 7`): mark `INSUFFICIENT_HISTORY`. Unless usable stock is already `0` (active stockout -> `CRITICAL` + `INSUFFICIENT_HISTORY`), assign risk level **`UNKNOWN`**, confidence `LOW`, and do NOT silently emit a false `LOW` risk!
  - For continuous series (`zero_ratio < 0.40`): impute missing dates using same-day-of-week observed median (fallback: overall observed median) and emit `MISSING_DAYS_IMPUTED`.
  - For intermittent series (`zero_ratio >= 0.40`): exclude missing reporting days from inter-demand interval calculation (so missing reports do not deflate demand) and emit `MISSING_DAYS_SKIPPED_INTERMITTENT`.
  - If missing fraction `> 0.30`: emit `HIGH_MISSING_DATA` and cap confidence at `LOW`.
- **Right-Censored Depletion**: If the P10, P50, or P90 survival day exceeds `ANALYSIS_HORIZON_DAYS (60)`, mark `censored_p10 / censored_p50 / censored_p90 = True` and set the corresponding numeric day field to `None` with display label `"No stockout within 60-day horizon"`.

### 7.4 Batch-Vectorised Damped-Trend Holt-Winters, Croston-SBA & EWMA
- **Batch-Vectorised Additive Damped-Trend Holt-Winters (`n >= 28`, `zero_ratio < 0.40`)**:
  - Fits ALL eligible series simultaneously in 2D/3D `numpy` arrays `(N_series, G_grid)` over a fixed grid of `24` `(alpha, beta, gamma, phi)` combinations (`phi in {0.85, 0.95}` damping factor prevents multi-week linear blowup), selecting per-series minimum in-sample SSE in a single vectorised sweep over `t = 0..T-1`.
  - Complexity: `O(N_series * G * T)` in C-backed numpy. *(Estimated runtime for ~250 series x 24 grid x 180 days: < 0.2 s — **estimate only, to be measured in Phase 1 benchmark gate**.)*
- **Croston-SBA (`n >= 14`, `zero_ratio >= 0.40`, `>= 4` non-zero days)**:
  - Demand size $z_t$ and inter-demand interval $p_t$ smoothed with $\alpha = 0.15$; bias-corrected rate $\hat{d} = (1 - \alpha/2)(z_t / p_t)$.
- **EWMA Fallback (`7 <= n < 28` or `< 4` non-zero days)**:
  - Exponentially weighted moving average ($\alpha = 0.30$) with `EWMA_FALLBACK` flag and lowered confidence.
- **Empirical Residual Bootstrap**:
  - `B = 500` seeded vectorised trajectories sampled from in-sample one-step residuals, clamped `>= 0`, yielding P10/P50/P90 daily bands over `60` days.

### 7.5 Smart Redistribution Constraints & Feasibility
- **Surplus**: `surplus = max(0, usable_stock - (horizon_demand_p50_14d + safety_stock))` using the unified safety-stock formula; donor batches ordered FEFO-first so expiring surplus is rescued first while keeping `safety_stock` from non-expired stock.
- **7 Hard Constraints (enforced at proposal generation AND re-validated on `APPROVE` and `COMPLETE`)**:
  1. Donor remaining usable stock `>= donor.safety_stock`.
  2. **Conservative Transit Feasibility**: `eta_days + DISPATCH_BUFFER_DAYS < receiver.days_to_stockout_p10` (default `DISPATCH_BUFFER_DAYS = 0.5` days / 12 hours; if `days_to_stockout_p10` is censored `> 60`, trivially feasible). Using `P10` + dispatch buffer ensures transfers arrive in time even under pessimistic demand surges!
  3. `remaining_shelf_life_on_arrival_days >= MIN_TRANSFER_SHELF_LIFE_DAYS (14)` AND `transfer_qty <= receiver_consumable_before_batch_expiry` under FEFO.
  4. Total outgoing units allocated from donor `<= donor.vehicle_capacity_units`.
  5. `distance_km <= MAX_TRANSFER_DISTANCE_KM (150 km)`.
  6. Cold-chain compatibility: if `medicine.requires_cold_chain`, both donor and receiver have `has_cold_chain == True`.
  7. Zero double-allocation: monotonic batch/donor/vehicle residual tracking at generation + `reserved_quantity` optimistic-locked reservation at approval.
- **Algorithm**: Urgency-ranked constrained greedy matcher with deterministic composite score (`expiry_rescue + risk_reduction - normalized_distance`). Complexity: `O(M * F^2 * B_avg * log(F * B_avg))` *(estimated < 15 ms — **estimate only, to be measured in Phase 1**)*.

### 7.6 Exact Dashboard KPI Definitions
- **`medicines_at_risk`**: Count of `(facility_id, medicine_id)` pairs with current risk level in `{CRITICAL, HIGH}` (plus separate count of `UNKNOWN` items flagged for data review).
- **`units_at_expiry_risk` & `cost_at_expiry_risk`**: Sum of `units_at_risk` (and `units_at_risk * unit_cost`) across all non-expired usable batches projected to expire unused under FEFO.
- **`wastage_avoided_units` & `wastage_avoided_cost`**: Sum of donor batch at-risk expiring units (and cost) rescued by `APPROVED` and `COMPLETED` transfer proposals. (Separately exposes `potential_wastage_avoided_units/cost` from active `PROPOSED` transfers so unapproved proposals are never misrepresented as realized savings.)
- **`stockouts_prevented`**: Count of `(facility_id, medicine_id)` items whose simulated risk drops from `{CRITICAL, HIGH}` to `{MEDIUM, LOW}` due to `APPROVED` and `COMPLETED` inbound transfers. (Separately exposes `potential_stockouts_prevented` for active `PROPOSED` transfers.)

---

## 8. Testing, Accessibility & Verification Strategy

### Test Suites
- **Unit (`tests/unit/`)**: Synthetic seasonal/trend damped Holt-Winters, Croston-SBA intermittent, EWMA short history, `< 7` days `UNKNOWN` risk, missing-day imputation rules, right-censored `> 60d` depletion, FEFO expired exclusion, expiry math, every redistribution constraint (positive + negative, including `P10 + dispatch_buffer`), procurement unified-SS/MOQ/pack/shelf/storage caps, KPI definitions, and explanation numeric-fidelity check.
- **Forecast Validation (`tests/unit/test_forecast_backtest.py`)**:
  - Holdout backtest proving damped Holt-Winters beats naive baseline (last-value / 7-day rolling mean) on synthetic seasonal+trend series (lower MAE & RMSE).
  - Empirical interval-coverage test verifying P10–P90 (80% nominal) bootstrap bands achieve calibrated coverage (`65%..95%`) on synthetic out-of-sample draws.
- **Property-Based (`tests/property/`)**: Hypothesis tests generating random valid supply networks asserting redistribution never violates any of the 7 hard constraints, never allocates expired or over-available stock, and never breaches donor safety stock.
- **Golden E2E (`tests/e2e/test_demo_scenario_golden.py`)**: Built FIRST in Phase 1A — verifies exact A/B/C x X/Y/Z stock, Facility A Medicine X stockout in ~4 days, Facility B surplus + expiry risk on X, valid B->A transfer proposal with before/after risk explanation, and human approval + simulated completion.
- **Integration & Negative Security (`tests/integration/`)**:
  - Auth/RBAC/BOLA (`401`, `403`), DB-backed revocation via `token_version` after logout, unknown-user dummy hash path, composite `(username, IP)` lockout (`429`), system-proposal approval allowed vs human self-approval blocked (`403`), mass assignment `extra="forbid"` (`422`), oversized body (`413`), forged/`alg:none`/expired JWT (`401`), missing/wrong CSRF (`403`), repeated `generate` deduplication, proposal expiry (`409`), live constraint re-validation failure on `approve`/`complete` (`409`), concurrent double-approval race (`200` + `409`), SQLite append-only audit triggers, and production `/docs` disabled check.
- **Frontend & Accessibility (`frontend/src/test/` + `scripts/check_contrast.py` + Playwright)**:
  - Automated + manual WCAG 2.2 AA strategy:
    1. `vitest` + Testing Library + `@vitest/coverage-v8` + `vitest-axe` (0 serious/critical violations on all 9 views).
    2. `scripts/check_contrast.py` checking every foreground/background token pair in `tokens.css` (`>= 4.5:1` text, `>= 3.0:1` large/UI).
    3. Playwright + `@axe-core/playwright` in real Chromium against the live FastAPI-served SPA (testing real rendered `color-contrast` + DOM rules across all views).
    4. Manual keyboard walkthrough, focus trap/restore, 200% zoom/320px responsiveness, and reduced-motion verification recorded in `ACCESSIBILITY.md`.

### Quantitative Gates
- **Backend coverage**: `>= 80%` overall, `>= 90%` on `backend/app/domain/`.
- **Frontend coverage**: Measured & reported via `@vitest/coverage-v8` (target `>= 80%`).
- **Performance (measured in Phase 1B gate via `scripts/benchmark.py`)**: Full 10x30 recompute `< 5.0 s`, cached `/api/v1/dashboard` p95 `< 300 ms`. (All earlier speed figures are estimates until measured.)
- **Security & Privacy Hygiene**: Clean `ruff`, `mypy`, `eslint`, `tsc --noEmit`, `bandit`, `pip-audit`, `npm audit`, and `scripts/secret_scan.py` (with local uncommitted denylist + `.pyc`/`.coverage`/cache/git-metadata checks).

---

## 9. Risks & Mitigations

| Risk | Severity | Mitigation |
|---|---|---|
| Python 3.14 wheel availability for scientific/crypto packages or `pip-tools` | Medium | Verify every package & lockfile tool via `pip index versions` before installing in Phase 0; log exact versions and tool choice in `REVIEW_LOG.md`. |
| Vectorised Holt-Winters grid fitting + 1000-trial MC latency exceeding 5 s | High | Benchmark immediately in Phase 1B gate before Phase 2; vectorise both fitting (`(N, G)`) and MC trials (`(M, H)`) in numpy; tune grid or trial count only if justified and documented. |
| Playwright Chromium binary download or sandbox network constraints | Medium | Keep network-requiring installs cleanly isolated; if Chromium cannot be installed inside sandbox, request unsandboxed install for Playwright browser download only; always pair with `scripts/check_contrast.py` + `vitest-axe` + `/browser` walkthrough. |
| Strict `style-src 'self'` CSP broken by chart or modal styling | Medium | Use zero `style={{...}}` in React and pure CSS classes + SVG geometric attributes (`x`, `y`, `width`, `height`, `d`, `cx`, `cy`, `r`, `className`); verify zero CSP console errors in real browser. |
| Stale proposal approved after stock/expiry changes | High | Re-validate all 7 hard constraints + `expires_on_date >= as_of_date` inside `BEGIN IMMEDIATE` transactions on BOTH `approve` and `complete`, returning `409 Conflict` on failure. |
| Accidental personal info, local paths, or cache artefacts in repo | High | Repo-local placeholder git author, strict `.gitignore`, `scripts/tasks.py clean`, and `scripts/secret_scan.py` supporting a local uncommitted privacy denylist + git metadata & artefact scan. |
| GNU `make` unavailable on Windows verification host | Low | `scripts/tasks.py` executes all workflows natively on Windows/macOS/Linux; `Makefile` is a clearly labelled thin wrapper; `README.md` documents both. |
