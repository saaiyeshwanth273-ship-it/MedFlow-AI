"""Measured performance benchmark for MedFlow AI (Phase 1 gate & final reporting)."""

from __future__ import annotations

import json
import os
import statistics
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
for _p in (str(ROOT), str(BACKEND_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from scripts.seed import seed_database  # noqa: E402

TARGET_RECOMPUTE_SECONDS = 5.0
TARGET_DASHBOARD_P95_MS = 300.0


def run_benchmark() -> dict[str, object]:
    """Measure cold full-network recompute latency and cached /api/v1/dashboard p95 latency."""
    bench_pw = "BenchmarkTemp!Pass2026"
    os.environ["SEED_OFFICER1_PASSWORD"] = bench_pw

    with tempfile.TemporaryDirectory() as tmp_dir:
        db_path = Path(tmp_dir) / "benchmark.db"
        cfg = Settings(
            app_env="development",
            jwt_secret_key="b" * 48,
            database_url=f"sqlite:///{db_path.as_posix()}",
            seed_value=42,
            simulation_as_of_date=date(2026, 6, 30),
            global_rate_limit_per_min=5000,
        )
        seed_database(cfg)
        app = create_app(cfg)

        recompute_times_s: list[float] = []
        dashboard_times_ms: list[float] = []

        with TestClient(app) as client:
            login_resp = client.post(
                "/api/v1/auth/login", json={"username": "officer_1", "password": bench_pw}
            )
            if login_resp.status_code != 200:
                raise RuntimeError(f"Benchmark login failed: {login_resp.status_code}")

            container = app.state.container
            # 1. Measure 5 full cold recomputes of the 10x30 main network
            for _ in range(5):
                container.analytics.invalidate("main")
                t0 = time.perf_counter()
                with container.session_factory() as db:
                    analysis = container.analytics.get_analysis(db, "main")
                recompute_times_s.append(time.perf_counter() - t0)

            pair_count = len(analysis.snapshot.stockout_risks)

            # Warm dashboard once, then measure 100 cached GET /api/v1/dashboard requests
            warm = client.get("/api/v1/dashboard?scenario=main")
            if warm.status_code != 200:
                raise RuntimeError(f"Dashboard warmup failed: {warm.status_code}")

            for _ in range(100):
                t0 = time.perf_counter()
                resp = client.get("/api/v1/dashboard?scenario=main")
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                if resp.status_code != 200:
                    raise RuntimeError(f"Dashboard request failed: {resp.status_code}")
                dashboard_times_ms.append(elapsed_ms)

            cache_stats = dict(container.analytics.cache_stats)

    recompute_sorted = sorted(recompute_times_s)
    dash_sorted = sorted(dashboard_times_ms)
    dash_p50 = dash_sorted[int(0.50 * len(dash_sorted))]
    dash_p95 = dash_sorted[int(0.95 * len(dash_sorted)) - 1]
    dash_p99 = dash_sorted[int(0.99 * len(dash_sorted)) - 1]
    recompute_median = statistics.median(recompute_sorted)
    recompute_max = max(recompute_sorted)

    report: dict[str, object] = {
        "active_facility_medicine_pairs": pair_count,
        "recompute_runs": len(recompute_times_s),
        "recompute_min_s": round(min(recompute_sorted), 3),
        "recompute_median_s": round(recompute_median, 3),
        "recompute_max_s": round(recompute_max, 3),
        "recompute_target_s": TARGET_RECOMPUTE_SECONDS,
        "recompute_pass": recompute_max < TARGET_RECOMPUTE_SECONDS,
        "cached_dashboard_requests": len(dashboard_times_ms),
        "cached_dashboard_p50_ms": round(dash_p50, 2),
        "cached_dashboard_p95_ms": round(dash_p95, 2),
        "cached_dashboard_p99_ms": round(dash_p99, 2),
        "cached_dashboard_p95_target_ms": TARGET_DASHBOARD_P95_MS,
        "cached_dashboard_pass": dash_p95 < TARGET_DASHBOARD_P95_MS,
        "cache_stats": cache_stats,
    }
    return report


def main() -> None:
    """Run benchmark and print measured JSON metrics."""
    report = run_benchmark()
    print(json.dumps(report, indent=2))
    if not (report["recompute_pass"] and report["cached_dashboard_pass"]):
        sys.exit(1)


if __name__ == "__main__":
    main()
