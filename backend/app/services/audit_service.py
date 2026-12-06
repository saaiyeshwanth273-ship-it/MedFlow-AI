"""Append-only audit logging service with automatic correlation ID binding."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import correlation_id_ctx
from app.db.models import User
from app.repositories.audit_repo import AuditRepository
from app.schemas.audit import AuditLogResponse


def record_audit_event(
    db: Session,
    *,
    actor: User | None,
    actor_username_override: str | None = None,
    action: str,
    resource_type: str,
    resource_id: str | int,
    outcome: str,
    detail: dict[str, Any] | None = None,
) -> None:
    """Append a structured, sanitized governance event to audit_logs."""
    repo = AuditRepository(db)
    repo.append(
        correlation_id=correlation_id_ctx.get(),
        actor_user_id=actor.id if actor is not None else None,
        actor_username=actor.username if actor is not None else (actor_username_override or "anon"),
        actor_role=actor.role if actor is not None else "anonymous",
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        outcome=outcome,
        detail=detail,
    )


def list_audit_events(
    db: Session,
    *,
    page: int,
    page_size: int,
    action: str | None = None,
    outcome: str | None = None,
    actor_username: str | None = None,
) -> tuple[list[AuditLogResponse], int]:
    """Return paginated newest-first audit log records."""
    rows, total = AuditRepository(db).list_paginated(
        page=page,
        page_size=page_size,
        action=action,
        outcome=outcome,
        actor_username=actor_username,
    )
    items = [
        AuditLogResponse(
            id=r.id,
            timestamp_utc=r.timestamp_utc,
            correlation_id=r.correlation_id,
            actor_user_id=r.actor_user_id,
            actor_username=r.actor_username,
            actor_role=r.actor_role,
            action=r.action,
            resource_type=r.resource_type,
            resource_id=r.resource_id,
            outcome=r.outcome,
            detail=json.loads(r.detail_json or "{}"),
        )
        for r in rows
    ]
    return items, total
