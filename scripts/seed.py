"""Reproducible deterministic database seeder for MedFlow AI (Main + Demo scenarios)."""

from __future__ import annotations

import os
import secrets
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import Settings, get_settings  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.models import User  # noqa: E402
from app.db.session import build_engine, create_session_factory, init_db  # noqa: E402
from app.domain.simulator import generate_demo_scenario, generate_main_network  # noqa: E402
from app.repositories.seed_repo import persist_scenario  # noqa: E402


def _resolve_password(env_var: str) -> tuple[str, bool]:
    """Read an optional seed password from env or generate a strong random password once."""
    from_env = os.environ.get(env_var, "").strip()
    if from_env:
        return from_env, False
    return secrets.token_urlsafe(16), True


def seed_users(db: Session, manager_facility_id: int | None) -> dict[str, tuple[str, str]]:
    """Seed inactive system_optimizer actor plus RBAC accounts with non-hardcoded passwords."""
    accounts = [
        ("system_optimizer", "system", None, False, None),
        ("officer_1", "supply_officer", None, True, "SEED_OFFICER1_PASSWORD"),
        ("officer_2", "supply_officer", None, True, "SEED_OFFICER2_PASSWORD"),
        ("manager_a", "facility_manager", manager_facility_id, True, "SEED_MANAGER_PASSWORD"),
        ("viewer_1", "viewer", None, True, "SEED_VIEWER_PASSWORD"),
    ]
    printed_credentials: dict[str, tuple[str, str]] = {}

    for username, role, fac_id, active, env_key in accounts:
        existing = db.execute(select(User).where(User.username == username)).scalar_one_or_none()
        if not active:
            pw_hash = hash_password(secrets.token_urlsafe(32))
            if existing is None:
                db.add(
                    User(
                        username=username,
                        password_hash=pw_hash,
                        role=role,
                        facility_id=None,
                        is_active=False,
                    )
                )
            continue

        assert env_key is not None  # noqa: S101 - guaranteed for active accounts
        plain_pw, was_generated = _resolve_password(env_key)
        pw_hash = hash_password(plain_pw)
        if existing is None:
            db.add(
                User(
                    username=username,
                    password_hash=pw_hash,
                    role=role,
                    facility_id=fac_id,
                    is_active=True,
                )
            )
        else:
            existing.password_hash = pw_hash
            existing.role = role
            existing.facility_id = fac_id
            existing.is_active = True
            existing.token_version += 1
        source_note = "generated" if was_generated else f"env:{env_key}"
        printed_credentials[username] = (role, f"{plain_pw} ({source_note})")

    db.flush()
    return printed_credentials


def seed_database(
    settings: Settings | None = None,
    *,
    as_of_date: date | None = None,
    seed_value: int | None = None,
) -> dict[str, tuple[str, str]]:
    """Initialize SQLite schema and seed both main (10x30) and demo (A/B/C) scenarios."""
    cfg = settings or get_settings()
    eff_date = as_of_date or cfg.simulation_as_of_date
    eff_seed = seed_value if seed_value is not None else cfg.seed_value

    engine = build_engine(cfg.database_url)
    init_db(engine)
    session_factory = create_session_factory(engine)

    main_data = generate_main_network(as_of_date=eff_date, seed=eff_seed)
    demo_data = generate_demo_scenario(as_of_date=eff_date, seed=eff_seed)

    with session_factory() as db:
        main_facs = persist_scenario(db, main_data)
        persist_scenario(db, demo_data)
        credentials = seed_users(db, manager_facility_id=main_facs.get("DH-01"))
        db.commit()

    engine.dispose()
    return credentials


def main() -> None:
    """CLI entrypoint for seeding the local SQLite database."""
    cfg = get_settings()
    creds = seed_database(cfg)
    print(f"[seed] Seeded main (10x30) and demo (A/B/C) at as_of_date={cfg.simulation_as_of_date}")
    print("[seed] Demo credentials (shown once; store safely or override via env vars):")
    for username, (role, pw_info) in creds.items():
        print(f"  - {username} [{role}]: {pw_info}")


if __name__ == "__main__":
    main()
