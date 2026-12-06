"""Strict request/response schemas for stock redistribution proposals."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import Field

from app.schemas.analytics import EvidenceResponse
from app.schemas.common import ScenarioKey, StrictSchema


class GenerateProposalsRequest(StrictSchema):
    """Triggers deterministic optimizer proposal generation (deduplicated)."""

    scenario: ScenarioKey = "main"


class CreateHumanTransferRequest(StrictSchema):
    """Human-authored transfer proposal subject to BOLA, constraints, & no self-approval."""

    scenario: ScenarioKey = "main"
    from_facility_id: int = Field(ge=1)
    to_facility_id: int = Field(ge=1)
    medicine_id: int = Field(ge=1)
    batch_id: int = Field(ge=1)
    quantity: int = Field(ge=1, le=100_000)


class ProposalDecisionRequest(StrictSchema):
    """Decision payload for approve/reject/complete endpoints."""

    decision_note: str = Field(default="", max_length=400)


class RejectDecisionRequest(StrictSchema):
    """Rejection requires a human-provided reason for the audit log."""

    decision_note: str = Field(min_length=3, max_length=400)


class TransferProposalResponse(StrictSchema):
    """Serialized transfer proposal with lifecycle state, source, TTL, and evidence."""

    id: int
    scenario_key: str
    from_facility_id: int
    from_facility_name: str
    to_facility_id: int
    to_facility_name: str
    medicine_id: int
    medicine_name: str
    unit: str
    batch_id: int
    batch_code: str
    quantity: int
    distance_km: float
    eta_hours: float
    remaining_shelf_life_on_arrival_days: int
    estimated_cost: float
    risk_before: str
    risk_after: str
    stockout_prob_before: float
    stockout_prob_after: float
    expiry_units_rescued: int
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


class GenerateProposalsResponse(StrictSchema):
    """Result summary returned by POST /api/v1/redistribution/generate."""

    created_count: int
    skipped_duplicates: int
    expired_swept: int
    proposals: list[TransferProposalResponse]
