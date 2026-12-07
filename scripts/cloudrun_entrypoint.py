"""Production container entrypoint for Google Cloud Run (idempotent seed + Uvicorn)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

import uvicorn
from sqlalchemy import func, select

from app.core.config import Settings, get_settings
from app.db.models import User
from app.db.session import build_engine, create_session_factory, init_db
from app.main import create_app
from scripts.seed import seed_database


@dataclass(frozen=True)
class UvicornLaunchConfig:
    """Validated single-worker Uvicorn runtime settings for Cloud Run."""

    host: str
    port: int
    proxy_headers: bool
    forwarded_allow_ips: str | None
    server_header: bool = False
    timeout_graceful_shutdown: int = 10


def ensure_seeded(cfg: Settings) -> bool:
    """Initialize schema and seed deterministic scenarios once without logging secrets."""
    engine = build_engine(cfg.database_url)
    try:
        init_db(engine)
        session_factory = create_session_factory(engine)
        with session_factory() as db:
            existing_users = int(db.scalar(select(func.count(User.id))) or 0)
    finally:
        engine.dispose()

    if existing_users > 0:
        print(
            f"[entrypoint] Existing database detected ({existing_users} users); skipping re-seed."
        )
        return False

    creds = seed_database(cfg)
    print(
        "[entrypoint] Seeded deterministic main (10x30) and demo (A/B/C) scenarios "
        f"(as_of_date={cfg.simulation_as_of_date}, active_accounts={len(creds)})."
    )
    return True


def _parse_bool(raw: str | None, *, default: bool) -> bool:
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _parse_port(raw: str | None, fallback: int) -> int:
    value = fallback if raw is None or not raw.strip() else int(raw.strip())
    if not 1 <= value <= 65535:
        raise ValueError(f"PORT must be between 1 and 65535, got {value}.")
    return value


def build_uvicorn_config(
    cfg: Settings,
    env: Mapping[str, str] | None = None,
) -> UvicornLaunchConfig:
    """Resolve Cloud Run HOST, PORT, and trusted reverse-proxy settings."""
    source = os.environ if env is None else env
    host = source.get("HOST", "").strip() or cfg.host
    port = _parse_port(source.get("PORT"), cfg.port)
    trust_proxy = _parse_bool(
        source.get("TRUST_PROXY_HEADERS"),
        default=(cfg.app_env == "production"),
    )
    return UvicornLaunchConfig(
        host=host,
        port=port,
        proxy_headers=trust_proxy,
        forwarded_allow_ips="*" if trust_proxy else None,
    )


def main() -> None:
    """Validate configuration, ensure seeded SQLite state, and run single-worker Uvicorn."""
    cfg = get_settings()
    ensure_seeded(cfg)
    launch = build_uvicorn_config(cfg)
    uvicorn.run(
        create_app(cfg),
        host=launch.host,
        port=launch.port,
        proxy_headers=launch.proxy_headers,
        forwarded_allow_ips=launch.forwarded_allow_ips,
        server_header=launch.server_header,
        timeout_graceful_shutdown=launch.timeout_graceful_shutdown,
    )


if __name__ == "__main__":
    main()
