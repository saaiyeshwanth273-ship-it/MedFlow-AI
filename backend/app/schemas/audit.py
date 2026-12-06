"""Response schemas for append-only audit logs and canonical Demo Scenario view."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from app.schemas.analytics import (
    DashboardKpisResponse,
    ExpiryRiskResponse,
    InsightResponse,
    StockoutRiskResponse,
)
from app.schemas.common import StrictSchema
from app.schemas.procurement import ProcurementRecommendationResponse
from app.schemas.redistribution import TransferProposalResponse


class AuditLogResponse(StrictSchema):
    """Serialized append-only audit log record."""

    id: int
    timestamp_utc: datetime
    correlation_id: str
    actor_user_id: int | None
    actor_username: str
    actor_role: str
    action: str
    resource_type: str
    resource_id: str
    outcome: str
    detail: dict[str, Any]


class DemoScenarioStockRow(StrictSchema):
    """Facility x Medicine stock matrix cell for the A/B/C Demo Scenario."""

    facility_code: str
    facility_name: str
    medicine_code: str
    medicine_name: str
    usable_stock: int
    days_to_stockout_label: str
    risk_level: str


class DemoScenarioResponse(StrictSchema):
    """Complete live snapshot of the canonical A/B/C x X/Y/Z problem-statement scenario."""

    as_of_date: date
    kpis: DashboardKpisResponse
    stock_matrix: list[DemoScenarioStockRow]
    stockout_risks: list[StockoutRiskResponse]
    expiry_risks: list[ExpiryRiskResponse]
    proposals: list[TransferProposalResponse]
    procurement_recommendations: list[ProcurementRecommendationResponse]
    insights: list[InsightResponse]
