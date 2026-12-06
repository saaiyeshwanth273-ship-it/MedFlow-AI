"""SQLite SQLAlchemy 2.x engine configuration (WAL, foreign keys, busy timeout)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base, install_audit_append_only_triggers


def _ensure_sqlite_directory(database_url: str) -> None:
    """Create parent folder for file-backed SQLite URLs before connecting."""
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        return
    raw_path = database_url[len(prefix) :]
    if raw_path in ("", ":memory:") or raw_path.startswith("file:"):
        return
    Path(raw_path).resolve().parent.mkdir(parents=True, exist_ok=True)


def build_engine(database_url: str) -> Engine:
    """Create a hardened SQLAlchemy engine with SQLite WAL and FK enforcement."""
    _ensure_sqlite_directory(database_url)
    is_memory = ":memory:" in database_url
    connect_args: dict[str, Any] = {"check_same_thread": False, "timeout": 15.0}
    kwargs: dict[str, Any] = {"connect_args": connect_args, "future": True}
    if is_memory:
        kwargs["poolclass"] = StaticPool

    engine = create_engine(database_url, **kwargs)

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA busy_timeout=5000;")
        if not is_memory:
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return a configured SQLAlchemy Session factory bound to the engine."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db(engine: Engine) -> None:
    """Create all tables, indexes, and append-only audit triggers."""
    import app.db.models  # noqa: F401 - register ORM models on Base.metadata

    Base.metadata.create_all(bind=engine)
    install_audit_append_only_triggers(engine)
