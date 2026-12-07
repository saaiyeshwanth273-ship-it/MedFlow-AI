"""Append-only Audit Log route restricted to supply_officer."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_supply_officer
from app.api.query_params import AuditQueryParams
from app.db.models import User
from app.schemas.audit import AuditLogResponse
from app.schemas.common import PaginatedResponse
from app.services.audit_service import AuditLogQuery, list_audit_events

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("", response_model=PaginatedResponse[AuditLogResponse])
def get_audit_logs(
    params: Annotated[AuditQueryParams, Depends()],
    _officer: User = Depends(require_supply_officer),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AuditLogResponse]:
    """Return paginated newest-first security and approval audit log entries."""
    query = AuditLogQuery(
        page=params.page,
        page_size=params.page_size,
        action=params.action,
        outcome=params.outcome,
        actor_username=params.actor_username,
    )
    items, total = list_audit_events(db, query)
    return PaginatedResponse(
        items=items, total=total, page=params.page, page_size=params.page_size
    )
