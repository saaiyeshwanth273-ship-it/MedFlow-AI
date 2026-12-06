"""Append-only Audit Log route restricted to supply_officer."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_supply_officer
from app.db.models import User
from app.schemas.audit import AuditLogResponse
from app.schemas.common import PaginatedResponse
from app.services.audit_service import list_audit_events

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("", response_model=PaginatedResponse[AuditLogResponse])
def get_audit_logs(
    action: str | None = Query(default=None, max_length=64),
    outcome: str | None = Query(default=None, max_length=32),
    actor_username: str | None = Query(default=None, max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _officer: User = Depends(require_supply_officer),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AuditLogResponse]:
    """Return paginated newest-first security and approval audit log entries."""
    items, total = list_audit_events(
        db,
        page=page,
        page_size=page_size,
        action=action,
        outcome=outcome,
        actor_username=actor_username,
    )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)
