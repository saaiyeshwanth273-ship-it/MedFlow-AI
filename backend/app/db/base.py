"""Declarative ORM base and SQLite append-only audit triggers."""

from __future__ import annotations

from sqlalchemy import Engine, text
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Shared SQLAlchemy 2.x declarative base for all MedFlow AI tables."""


_AUDIT_TRIGGERS: tuple[str, ...] = (
    """
    CREATE TRIGGER IF NOT EXISTS trg_audit_logs_no_update
    BEFORE UPDATE ON audit_logs
    BEGIN
        SELECT RAISE(ABORT, 'audit_logs is append-only');
    END;
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_audit_logs_no_delete
    BEFORE DELETE ON audit_logs
    BEGIN
        SELECT RAISE(ABORT, 'audit_logs is append-only');
    END;
    """,
)


def install_audit_append_only_triggers(engine: Engine) -> None:
    """Enforce database-level immutability on audit_logs via SQLite triggers."""
    if engine.dialect.name != "sqlite":
        return
    with engine.begin() as conn:
        for ddl in _AUDIT_TRIGGERS:
            conn.execute(text(ddl))
