"""Append-only audit log repository."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.logging import sanitize_log_payload
from app.db.models import AuditLog


class AuditRepository:
    """Provides append-only inserts and paginated filtered queries on audit_logs."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def append(
        self,
        *,
        correlation_id: str,
        actor_user_id: int | None,
        actor_username: str,
        actor_role: str,
        action: str,
        resource_type: str,
        resource_id: str,
        outcome: str,
        detail: dict[str, Any] | None = None,
    ) -> AuditLog:
        """Insert a sanitized audit entry (updates/deletes are blocked by DB triggers)."""
        safe_detail = sanitize_log_payload(detail or {})
        entry = AuditLog(
            correlation_id=correlation_id,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            actor_role=actor_role,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id),
            outcome=outcome,
            detail_json=json.dumps(safe_detail, default=str),
        )
        self._db.add(entry)
        self._db.flush()
        return entry

    def list_paginated(
        self,
        *,
        page: int,
        page_size: int,
        action: str | None = None,
        outcome: str | None = None,
        actor_username: str | None = None,
    ) -> tuple[list[AuditLog], int]:
        """Return newest-first paginated audit records with optional safe filters."""
        stmt = select(AuditLog)
        count_stmt = select(func.count()).select_from(AuditLog)
        if action:
            stmt = stmt.where(AuditLog.action == action)
            count_stmt = count_stmt.where(AuditLog.action == action)
        if outcome:
            stmt = stmt.where(AuditLog.outcome == outcome)
            count_stmt = count_stmt.where(AuditLog.outcome == outcome)
        if actor_username:
            stmt = stmt.where(AuditLog.actor_username == actor_username)
            count_stmt = count_stmt.where(AuditLog.actor_username == actor_username)

        total = int(self._db.execute(count_stmt).scalar_one())
        rows = (
            self._db.execute(
                stmt.order_by(desc(AuditLog.id)).offset((page - 1) * page_size).limit(page_size)
            )
            .scalars()
            .all()
        )
        return list(rows), total
