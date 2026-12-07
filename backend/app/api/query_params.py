"""Shared FastAPI query parameter and request-context dependency objects."""

from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import (
    AppContainer,
    get_container,
    get_current_user,
    get_db,
    require_csrf,
    require_supply_officer,
)
from app.db.models import User
from app.schemas.common import ScenarioKey

RiskLevelQuery = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"]
ExpiryActionQuery = Literal[
    "FLAG_FOR_DISPOSAL", "REDISTRIBUTE", "PRIORITISE_USE", "REDUCE_NEXT_ORDER", "NO_ACTION"
]
ProcurementStatusQuery = Literal["PROPOSED", "APPROVED", "REJECTED", "EXPIRED"]
TransferStatusQuery = Literal["PROPOSED", "APPROVED", "REJECTED", "COMPLETED", "EXPIRED"]
StockoutSortByQuery = Literal["risk", "days_to_stockout", "probability", "usable_stock"]
SortDirQuery = Literal["asc", "desc"]


@dataclass
class AuthedRequestDeps:
    """Bundled read-only dependencies for authenticated analytics endpoints."""

    db: Annotated[Session, Depends(get_db)]
    user: Annotated[User, Depends(get_current_user)]
    container: Annotated[AppContainer, Depends(get_container)]


@dataclass
class OfficerActionDeps:
    """Bundled dependencies for CSRF-protected supply officer mutation endpoints."""

    db: Annotated[Session, Depends(get_db)]
    actor: Annotated[User, Depends(require_supply_officer)]
    csrf_user: Annotated[User, Depends(require_csrf)]
    container: Annotated[AppContainer, Depends(get_container)]


@dataclass
class AuditQueryParams:
    """Query filters and pagination for GET /api/v1/audit-logs."""

    action: Annotated[str | None, Query(max_length=64)] = None
    outcome: Annotated[str | None, Query(max_length=32)] = None
    actor_username: Annotated[str | None, Query(max_length=64)] = None
    page: Annotated[int, Query(ge=1)] = 1
    page_size: Annotated[int, Query(ge=1, le=100)] = 25


@dataclass
class CatalogPageParams:
    """Scenario and pagination parameters for facility and medicine catalogs."""

    scenario: Annotated[ScenarioKey, Query()] = "main"
    page: Annotated[int, Query(ge=1)] = 1
    page_size: Annotated[int, Query(ge=1, le=100)] = 50


@dataclass
class ExpiryQueryParams:
    """Query filters and pagination for GET /api/v1/expiry-risk."""

    scenario: Annotated[ScenarioKey, Query()] = "main"
    facility_id: Annotated[int | None, Query(ge=1)] = None
    action: Annotated[ExpiryActionQuery | None, Query()] = None
    only_at_risk: Annotated[bool, Query()] = False
    max_days_to_expiry: Annotated[int | None, Query(ge=-365, le=1000)] = None
    page: Annotated[int, Query(ge=1)] = 1
    page_size: Annotated[int, Query(ge=1, le=100)] = 25


@dataclass
class InsightsQueryParams:
    """Query filters and pagination for GET /api/v1/insights."""

    scenario: Annotated[ScenarioKey, Query()] = "main"
    risk_level: Annotated[RiskLevelQuery | None, Query()] = None
    facility_id: Annotated[int | None, Query(ge=1)] = None
    page: Annotated[int, Query(ge=1)] = 1
    page_size: Annotated[int, Query(ge=1, le=100)] = 20


@dataclass
class ProcurementRecsQueryParams:
    """Query filters and pagination for GET /api/v1/procurement/recommendations."""

    scenario: Annotated[ScenarioKey, Query()] = "main"
    facility_id: Annotated[int | None, Query(ge=1)] = None
    page: Annotated[int, Query(ge=1)] = 1
    page_size: Annotated[int, Query(ge=1, le=100)] = 25


@dataclass
class ProcurementProposalsQueryParams:
    """Query filters and pagination for GET /api/v1/procurement/proposals."""

    scenario: Annotated[ScenarioKey, Query()] = "main"
    status: Annotated[ProcurementStatusQuery | None, Query()] = None
    facility_id: Annotated[int | None, Query(ge=1)] = None
    page: Annotated[int, Query(ge=1)] = 1
    page_size: Annotated[int, Query(ge=1, le=100)] = 25


@dataclass
class TransferProposalsQueryParams:
    """Query filters and pagination for GET /api/v1/redistribution/proposals."""

    scenario: Annotated[ScenarioKey, Query()] = "main"
    status: Annotated[TransferStatusQuery | None, Query()] = None
    facility_id: Annotated[int | None, Query(ge=1)] = None
    medicine_id: Annotated[int | None, Query(ge=1)] = None
    page: Annotated[int, Query(ge=1)] = 1
    page_size: Annotated[int, Query(ge=1, le=100)] = 25


@dataclass
class StockoutQueryParams:
    """Query filters, sorting, and pagination for GET /api/v1/stockout-risk."""

    scenario: Annotated[ScenarioKey, Query()] = "main"
    facility_id: Annotated[int | None, Query(ge=1)] = None
    medicine_id: Annotated[int | None, Query(ge=1)] = None
    risk_level: Annotated[RiskLevelQuery | None, Query()] = None
    search: Annotated[str | None, Query(max_length=64)] = None
    sort_by: Annotated[StockoutSortByQuery, Query()] = "risk"
    sort_dir: Annotated[SortDirQuery, Query()] = "asc"
    page: Annotated[int, Query(ge=1)] = 1
    page_size: Annotated[int, Query(ge=1, le=100)] = 25
