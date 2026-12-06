"""Shared pytest fixtures providing isolated seeded SQLite test apps and auth helpers."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from scripts.seed import seed_database

TEST_PASSWORDS: dict[str, str] = {
    "officer_1": "TestOfficer1!Pass2026",
    "officer_2": "TestOfficer2!Pass2026",
    "manager_a": "TestManagerA!Pass2026",
    "viewer_1": "TestViewer1!Pass2026",
}


@pytest.fixture()
def seeded_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[tuple[Settings, Path], None, None]:
    """Create a fresh file-backed SQLite DB seeded deterministically with known test passwords."""
    monkeypatch.setenv("SEED_OFFICER1_PASSWORD", TEST_PASSWORDS["officer_1"])
    monkeypatch.setenv("SEED_OFFICER2_PASSWORD", TEST_PASSWORDS["officer_2"])
    monkeypatch.setenv("SEED_MANAGER_PASSWORD", TEST_PASSWORDS["manager_a"])
    monkeypatch.setenv("SEED_VIEWER_PASSWORD", TEST_PASSWORDS["viewer_1"])

    db_path = tmp_path / "medflow_test.db"
    cfg = Settings(
        app_env="development",
        jwt_secret_key="t" * 48,
        database_url=f"sqlite:///{db_path.as_posix()}",
        seed_value=42,
        simulation_as_of_date=date(2026, 6, 30),
        global_rate_limit_per_min=1000,
        login_max_attempts=4,
        login_lockout_seconds=120,
        login_ip_max_attempts_per_min=50,
    )
    seed_database(cfg)
    yield cfg, db_path


@pytest.fixture()
def client(seeded_env: tuple[Settings, Path]) -> Generator[TestClient, None, None]:
    """Yield an isolated FastAPI TestClient wired to the seeded SQLite database."""
    cfg, _ = seeded_env
    app = create_app(cfg)
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.state.container.engine.dispose()


def login_client(test_client: TestClient, username: str) -> dict[str, str]:
    """Log in as a seeded test user and return headers containing the CSRF token."""
    resp = test_client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": TEST_PASSWORDS[username]},
    )
    assert resp.status_code == 200, f"Login failed for {username}: {resp.text}"
    body: dict[str, Any] = resp.json()
    csrf = str(body["csrf_token"])
    return {"X-CSRF-Token": csrf}
