"""Shared strict schema base, pagination envelope, and safe error contract."""

from __future__ import annotations

from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")
ScenarioKey = Literal["main", "demo"]


class StrictSchema(BaseModel):
    """Base schema forbidding unknown fields to block mass assignment."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PaginatedResponse(StrictSchema, Generic[T]):
    """Uniform pagination envelope for all list endpoints."""

    items: list[T]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)


class ErrorResponse(StrictSchema):
    """Generic safe client error envelope with correlation ID (zero stack traces)."""

    code: str
    message: str
    correlation_id: str


class HealthResponse(StrictSchema):
    """Minimal liveness payload without internal diagnostics."""

    status: Literal["ok"] = "ok"
