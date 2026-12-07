"""Append-only audit log repository."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.logging import sanitize_log_payload
from app.db.models import AuditLog


@dataclass(frozen=True)
class AuditEventRecord:
    """Structured audit log entry persisted via AuditRepository.append."""

    correlation_id: str
    actor_user_id: int | None
    actor_username: str
    actor_role: str
    action: str
    resource_type: str
    resource_id: str
    outcome: str
    detail: dict[str, Any] | None = None


@dataclass(frozen=True)
class AuditLogQuery:
    """Paginated filter specification for querying audit log entries."""

    page: int
    page_size: int
    action: str | None = None
    outcome: str | None = None
    actor_username: str | None = None


class AuditRepository:
    """Provides append-only inserts and paginated filtered queries on audit_logs."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def append(self, record: AuditEventRecord) -> AuditLog:
        """Insert a sanitized audit entry (updates/deletes are blocked by DB triggers)."""
        safe_detail = sanitize_log_payload(record.detail or {})
        entry = AuditLog(
            correlation_id=record.correlation_id,
            actor_user_id=record.actor_user_id,
            actor_username=record.actor_username,
            actor_role=record.actor_role,
            action=record.action,
            resource_type=record.resource_type,
            resource_id=str(record.resource_id),
            outcome=record.outcome,
            detail_json=json.dumps(safe_detail, default=str),
        )
        self._db.add(entry)
        self._db.flush()
        return entry

    def list_paginated(self, query: AuditLogQuery) -> tuple[list[AuditLog], int]:
        """Return newest-first paginated audit records with optional safe filters."""
        stmt = select(AuditLog)
        count_stmt = select(func.count()).select_from(AuditLog)
        if query.action:
            stmt = stmt.where(AuditLog.action == query.action)
            count_stmt = count_stmt.where(AuditLog.action == query.action)
        if query.outcome:
            stmt = stmt.where(AuditLog.outcome == query.outcome)
            count_stmt = count_stmt.where(AuditLog.outcome == query.outcome)
        if query.actor_username:
            stmt = stmt.where(AuditLog.actor_username == query.actor_username)
            count_stmt = count_stmt.where(AuditLog.actor_username == query.actor_username)

        total = int(self._db.execute(count_stmt).scalar_one())
        rows = (
            self._db.execute(
                stmt.order_by(desc(AuditLog.id))
                .offset((query.page - 1) * query.page_size)
                .limit(query.page_size)
            )
            .scalars()
            .all()
        )
        return list(rows), total
