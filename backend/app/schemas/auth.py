"""Authentication request and user profile response schemas (never expose hashes)."""

from __future__ import annotations

from datetime import date

from pydantic import Field

from app.schemas.common import StrictSchema


class LoginRequest(StrictSchema):
    """Credentials submitted to /api/v1/auth/login."""

    username: str = Field(min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=1, max_length=128)


class UserProfileResponse(StrictSchema):
    """Safe user metadata returned to authenticated clients."""

    id: int
    username: str
    role: str
    facility_id: int | None
    csrf_token: str | None = None


class AuthMeResponse(StrictSchema):
    """Current session identity paired with persisted simulation as_of_date."""

    user: UserProfileResponse
    as_of_date: date
    demo_as_of_date: date
