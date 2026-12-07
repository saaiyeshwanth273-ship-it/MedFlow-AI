# ASSUMPTIONS.md — MedFlow AI Engineering, Domain & Scope Assumptions

This document records every design, domain, algorithmic, security, operational, and scope assumption adopted for **MedFlow AI** so reviewers and operators can audit how each decision traces back to the problem statement.

---

## 1. Scope & Explicit Cuts

- **Delivered scope**: All P0 core intelligence modules (deterministic simulated network + canonical A/B/C demo scenario, stockout prediction, FEFO expiry intelligence, constrained smart redistribution with human approval lifecycle), all P1 modules (post-redistribution procurement planning, structured evidence-based explainability, RBAC + append-only audit trail, accessible 9-view React/TypeScript SPA), and full security/accessibility/performance hardening.
- **Explicitly cut P2 items** (approved scope reduction to maximize depth, correctness, and verification quality):
  1. CSV bulk import/export endpoints and UI.
  2. Interactive What-If demand/supply scenario simulator.
  3. `docker-compose` multi-service orchestration (a standalone multi-stage `Dockerfile` + `scripts/cloudrun_entrypoint.py` was later added on explicit user request for single-instance Google Cloud Run deployment with `--max-instances=1`).
- **No physical execution**: All stock transfers and procurement orders are **proposals** requiring explicit human approval. "Complete (simulated)" mutates only the local simulated SQLite database to demonstrate post-transfer inventory and KPI effects; there are no external hospital ERP, pharmacy dispensing, or vehicle routing integrations.
- **No patient data (PHI/PII)**: Every record is synthetic facility-level aggregate medicine consumption and batch inventory. No patient identifiers, prescriptions, or clinical notes exist anywhere in the schema or payloads.

---

## 2. Deterministic Simulation & Clock Anchor

- **Persisted simulation date (`as_of_date`)**: Seeded into `simulation_metadata.as_of_date` (`2026-06-30` by default). All forecasting, FEFO depletion, expiry horizon calculations, proposal expiration (`expires_on_date`), and procurement order-by dates anchor exclusively to `as_of_date`, never the server wall clock (`date.today()`).
  - *Rationale*: Guarantees deterministic reproducibility across dates, CI runs, and evaluator reviews without time-drift failures.
  - *Exception*: HTTP JWT issuance/expiry (`iat`/`exp`), rate-limiting windows, and audit log timestamps (`created_at`) intentionally use UTC wall-clock time (`datetime.now(timezone.utc)`) because they govern live request security rather than historical stock analytics.
- **Seed reproducibility**: `scripts/seed.py` (invoked via `PYTHONPATH=backend python -m scripts.seed` or `tasks.py seed`) uses `SEED_VALUE=42` with isolated NumPy `Generator(PCG64(seed))` instances per scenario so `main` (10 facilities x 30 medicines = 280 active stocked pairs, excluding cold-chain biologics at non-cold-chain rural PHCs) and `demo` (canonical Facilities A/B/C x Medicines X/Y/Z) produce identical rows on every run.
- **Road travel model**: Inter-facility road distance is approximated as `haversine_km(lat1, lon1, lat2, lon2) * 1.3` (circuity factor), with assumed average transport speed of `40 km/h` plus a fixed `0.5`-day (`12`-hour) dispatch and loading buffer when testing transfer arrival feasibility.

---

## 3. Forecasting, Depletion & Inventory Assumptions

- **Unified analysis horizon**: `ANALYSIS_HORIZON_DAYS = 60` across forecasting, FEFO depletion, expiry estimation, redistribution surplus calculation, and procurement planning.
- **Right-censored stockout reporting**: If usable stock is not exhausted within 60 days, median depletion is reported explicitly as right-censored (`censored_p50 = true`, label `"No stockout within 60-day horizon"`) rather than an arbitrary extrapolated day count.
- **Insufficient history (`UNKNOWN` risk state)**: Facility-medicine pairs with fewer than `7` observed consumption days are assigned `risk_level = "UNKNOWN"` with `data_quality_flags = ["INSUFFICIENT_HISTORY"]` (unless current usable stock is `0`, which escalates directly to `CRITICAL`).
- **Missing-day handling**:
  - Continuous-demand series: missing days are imputed via same-weekday median (falling back to global observed median) before Holt-Winters / EWMA fitting, and flagged with `MISSING_DAYS_IMPUTED`.
  - Intermittent-demand series (zero-demand fraction `>= 40%`): missing days are preserved as `NaN` and skipped cleanly by Croston-SBA rather than treated as false zeros.
- **Forecasting method selection**:
  - `>= 28` observed days and `< 40%` zero days: Batch-vectorised damped-trend additive Holt-Winters (`period=7`, damping `phi=0.90`) fitted via grid search across series in NumPy (`app/domain/forecast_models.py`).
  - `>= 14` observed days and `>= 40%` zero days: Syntetos-Boylan Approximation (Croston-SBA).
  - `7–27` observed days (non-intermittent): EWMA fallback (`alpha=0.30`).
  - Prediction intervals (`P10`/`P50`/`P90`) are computed from empirical one-step-ahead residuals via seeded vectorised bootstrap/Monte Carlo (`500` trials, `seed=42`).
- **Single unified safety-stock formula**:
  $$\text{SS} = z \sqrt{\mu_L \sigma_d^2 + \mu_d^2 \sigma_L^2}$$
  with $z = 1.645$ (~95% cycle service level), mean supplier lead time $\mu_L$, lead-time standard deviation $\sigma_L$, forecast daily demand $\mu_d$, and empirical daily demand standard deviation $\sigma_d$.
- **Strict 7-stage deterministic pipeline order** (`app/domain/pipeline.py`):
  1. Input validation (`validation.py`)
  2. Batch demand forecasting (`forecasting.py`)
  3. FEFO usable-stock depletion & seeded Monte Carlo stockout probability (`depletion.py`)
  4. Batch expiry wastage intelligence (`expiry.py`)
  5. Constrained smart redistribution optimization (`redistribution.py`)
  6. Post-redistribution procurement planning (`procurement.py`, accounting for usable stock + on-order + approved inbound transfers minus approved outbound transfers)
  7. Evidence-based explanation & KPI aggregation (`explainer.py`, `insights_kpi.py`)

---

## 4. Redistribution, Procurement & KPI Definitions

- **Transfer feasibility conservativeness**: A transfer is feasible only if `transit_days + 0.5 <= receiver_days_to_stockout_p10` (using the conservative 10th-percentile stockout time plus dispatch buffer).
- **Hard constraints (all 7 enforced during generation AND re-validated live on approve and complete)**:
  1. Donor retains at least `projected_demand_over_horizon + safety_stock` after transfer.
  2. `transit_days + dispatch_buffer <= receiver_days_to_stockout_p10`.
  3. Batch remaining shelf life upon arrival `>= 14` days AND receiver is projected to consume the transferred quantity before expiry.
  4. Transfer quantity fits within donor/network vehicle capacity (`vehicle_capacity_units`).
  5. Road distance `<= 250 km` (`MAX_TRANSFER_DISTANCE_KM`).
  6. Cold-chain compatibility (cold-chain medicines require `cold_chain_capable = true` at both donor and receiver).
  7. No double-allocation of batch units (reserved quantities on active `PROPOSED`/`APPROVED` proposals are tracked and guarded by SQLite `BEGIN IMMEDIATE` optimistic lock).
- **Governance separation**:
  - Optimizer-generated proposals record `requested_by = system_optimizer` (an inactive non-login actor) and `proposal_source = "OPTIMIZER"`, so any `supply_officer` may approve them.
  - Human-created proposals (`proposal_source = "HUMAN"`) enforce four-eyes separation: the requester cannot approve their own proposal (`403 Forbidden`).
  - Pending `PROPOSED` proposals automatically transition to `EXPIRED` once `as_of_date > expires_on_date` (default 3 days after creation or earlier if the target batch expires).
- **KPI definitions (strictly separating realised vs potential impact)**:
  - **Wastage Avoided (Approved/Completed)**: Sum of `estimated_expiry_units_saved` (and unit cost) strictly from transfers in `APPROVED` or `COMPLETED` state. Potential savings from `PROPOSED` transfers are displayed separately so unapproved recommendations are never counted as achieved outcomes.
  - **Stockouts Prevented (Approved/Completed)**: Count of `APPROVED`/`COMPLETED` transfers whose receiver was predicted `CRITICAL` or `HIGH` risk prior to transfer and whose arrival reduces predicted stockout probability below the high-risk threshold.

---

## 5. Runtime, Tooling & Deployment Assumptions

- **Single-origin deployment**: FastAPI serves both `/api/v1/*` and the compiled Vite SPA (`frontend/dist`) on the same origin (`http://127.0.0.1:8000`), enforcing `SameSite=Strict` HttpOnly auth cookies and empty default CORS (`[]`) in production to eliminate cross-origin credential exposure.
- **Cross-platform task runner**: GNU `make` is not preinstalled on Windows hosts. `scripts/tasks.py` (Python standard library only) is the canonical task runner across Windows (`py -3 scripts/tasks.py <target>` or `python scripts/tasks.py <target>`), macOS, and Linux (`python3 scripts/tasks.py <target>`); `Makefile` is a thin wrapper delegating to `scripts/tasks.py` and is explicitly labelled untested via GNU `make`.
- **Verified Python & Node runtimes**: Universal transitive lockfiles (`backend/requirements.txt`, `backend/requirements-dev.txt`) target Python `3.11+` and were verified on Windows x64 across **Python `3.11.9`, `3.12.10`, `3.13.14`, and `3.14.6`** (`93/93` passed on each). Frontend `package.json` `engines` (`^22.22.2 || ^24.15.0 || >=26.0.0`) was verified on Windows x64 across **Node `v22.23.5`, `v24.23.0`, and `v26.13.0`** (`26/26` passed on each). `SQLAlchemy==2.0.59` (2.0 LTS) and pure-Python `hypothesis==6.155.7` (`py3-none-any`) are pinned because newer unconditional Cython `.pyd` wheels triggered Windows Application Control blocks during verification. GitHub Actions CI (`.github/workflows/ci.yml`) is configured for Ubuntu Linux across Python `3.11`/`3.12` and Node `22`/`24`, and has NOT been run remotely.
- **No external API keys / offline AI core**: All statistical forecasting, optimization, and natural-language explanations run 100% locally and deterministically with zero external network calls or LLM keys.
