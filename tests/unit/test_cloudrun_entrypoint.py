"""Unit tests for Google Cloud Run container entrypoint and Dockerfile security hygiene."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.config import Settings
from scripts.cloudrun_entrypoint import build_uvicorn_config, ensure_seeded

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.unit
def test_ensure_seeded_is_idempotent_and_never_logs_passwords(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """First boot seeds SQLite once without printing passwords; second boot skips re-seed."""
    sentinel_pw = "UniqueCloudRunTestPass#987654"
    monkeypatch.setenv("SEED_OFFICER1_PASSWORD", sentinel_pw)
    db_file = tmp_path / "cloudrun_test.db"
    cfg = Settings(
        app_env="production",
        jwt_secret_key="c" * 48,
        database_url=f"sqlite:///{db_file.as_posix()}",
    )

    first_run = ensure_seeded(cfg)
    first_out = capsys.readouterr()
    assert first_run is True
    assert db_file.is_file()
    assert sentinel_pw not in first_out.out
    assert sentinel_pw not in first_out.err
    assert "active_accounts=4" in first_out.out

    second_run = ensure_seeded(cfg)
    second_out = capsys.readouterr()
    assert second_run is False
    assert "skipping re-seed" in second_out.out


@pytest.mark.unit
def test_build_uvicorn_config_honors_cloudrun_port_and_proxy_headers() -> None:
    """Production Cloud Run launch honors dynamic PORT, proxy headers, and hides Server header."""
    prod_cfg = Settings(app_env="production", jwt_secret_key="p" * 48)
    launch = build_uvicorn_config(prod_cfg, env={"HOST": "198.51.100.1", "PORT": "8080"})
    assert launch.host == "198.51.100.1"
    assert launch.port == 8080
    assert launch.proxy_headers is True
    assert launch.forwarded_allow_ips == "*"
    assert launch.server_header is False
    assert launch.timeout_graceful_shutdown == 10


@pytest.mark.unit
def test_build_uvicorn_config_dev_defaults_and_invalid_port() -> None:
    """Development mode disables proxy header trust by default and rejects out-of-range ports."""
    dev_cfg = Settings(app_env="development")
    launch = build_uvicorn_config(dev_cfg, env={})
    assert launch.host == "127.0.0.1"
    assert launch.port == 8000
    assert launch.proxy_headers is False
    assert launch.forwarded_allow_ips is None

    with pytest.raises(ValueError, match="PORT must be between 1 and 65535"):
        build_uvicorn_config(dev_cfg, env={"PORT": "70000"})


@pytest.mark.unit
def test_dockerfile_and_dockerignore_security_hygiene() -> None:
    """Dockerfile runs non-root in production mode and .dockerignore excludes secrets/DBs."""
    dockerfile = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    dockerignore = (REPO_ROOT / ".dockerignore").read_text(encoding="utf-8")

    assert "FROM node:24-slim AS frontend-builder" in dockerfile
    assert "FROM python:3.12-slim AS runtime" in dockerfile
    assert "APP_ENV=production" in dockerfile
    assert "HOST=0.0.0.0" in dockerfile
    assert "PORT=8080" in dockerfile
    assert "USER medflow" in dockerfile
    assert 'ENTRYPOINT ["python", "-m", "scripts.cloudrun_entrypoint"]' in dockerfile
    assert "JWT_SECRET_KEY" not in dockerfile
    assert "SEED_OFFICER1_PASSWORD" not in dockerfile

    for excluded in (".git", ".env", ".local-privacy-denylist.txt", "data", "**/*.db"):
        assert excluded in dockerignore
