"""Append-only audit logging service with automatic correlation ID binding."""

from __future__ import annotations

import json
from typing import Any, NotRequired, TypedDict, Unpack

from sqlalchemy.orm import Session

from app.core.logging import correlation_id_ctx
from app.db.models import User
from app.repositories.audit_repo import AuditEventRecord, AuditLogQuery, AuditRepository
from app.schemas.audit import AuditLogResponse

__all__ = ["AuditEventKwargs", "AuditLogQuery", "list_audit_events", "record_audit_event"]


class AuditEventKwargs(TypedDict):
    """Keyword-argument contract for ``record_audit_event``."""

    actor: User | None
    actor_username_override: NotRequired[str | None]
    action: str
    resource_type: str
    resource_id: str | int
    outcome: str
    detail: NotRequired[dict[str, Any] | None]


def record_audit_event(db: Session, **kwargs: Unpack[AuditEventKwargs]) -> None:
    """Append a structured, sanitized governance event to audit_logs."""
    actor = kwargs["actor"]
    override = kwargs.get("actor_username_override")
    record = AuditEventRecord(
        correlation_id=correlation_id_ctx.get(),
        actor_user_id=actor.id if actor is not None else None,
        actor_username=actor.username if actor is not None else (override or "anon"),
        actor_role=actor.role if actor is not None else "anonymous",
        action=kwargs["action"],
        resource_type=kwargs["resource_type"],
        resource_id=str(kwargs["resource_id"]),
        outcome=kwargs["outcome"],
        detail=kwargs.get("detail"),
    )
    AuditRepository(db).append(record)


def list_audit_events(db: Session, query: AuditLogQuery) -> tuple[list[AuditLogResponse], int]:
    """Return paginated newest-first audit log records."""
    rows, total = AuditRepository(db).list_paginated(query)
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
