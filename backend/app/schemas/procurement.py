"""Strict request/response schemas for post-redistribution procurement planning."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import Field

from app.schemas.analytics import EvidenceResponse
from app.schemas.common import ScenarioKey, StrictSchema


class ProcurementRecommendationResponse(StrictSchema):
    """Computed post-redistribution procurement recommendation."""

    facility_id: int
    facility_name: str
    medicine_id: int
    medicine_name: str
    unit: str
    recommended_quantity: int
    reorder_point: float
    target_stock_level: float
    net_stock_position: int
    approved_inbound_transfers: int
    on_order_quantity: int
    order_by_date: date
    urgency: str
    estimated_cost: float
    capped_by_shelf_life: bool
    capped_by_storage: bool
    reason: str
    evidence: EvidenceResponse


class CreateProcurementProposalRequest(StrictSchema):
    """Human-created procurement order proposal (BOLA-enforced)."""

    scenario: ScenarioKey = "main"
    facility_id: int = Field(ge=1)
    medicine_id: int = Field(ge=1)
    quantity: int | None = Field(default=None, ge=1, le=500_000)


class ProcurementProposalResponse(StrictSchema):
    """Persisted procurement proposal awaiting supply_officer approval."""

    id: int
    scenario_key: str
    facility_id: int
    facility_name: str
    medicine_id: int
    medicine_name: str
    unit: str
    recommended_quantity: int
    reorder_point: float
    target_stock_level: float
    order_by_date: date
    urgency: str
    estimated_cost: float
    status: str
    proposal_source: str
    expires_on_date: date
    requested_by_user_id: int
    requested_by_username: str
    decided_by_user_id: int | None
    decided_by_username: str | None
    decision_note: str | None
    version: int
    created_at_utc: datetime
    updated_at_utc: datetime
    evidence: EvidenceResponse
