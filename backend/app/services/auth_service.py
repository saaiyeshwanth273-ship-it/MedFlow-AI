"""Authentication service with dummy-hash timing defence, composite lockout, & revocation."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AuthenticationError
from app.core.rate_limit import RateLimiter
from app.core.security import create_access_token, generate_csrf_token, verify_password
from app.db.models import User
from app.repositories.user_repo import UserRepository
from app.services.audit_service import record_audit_event


@dataclass(frozen=True)
class LoginAttempt:
    """User credentials and source IP for a single login attempt."""

    username: str
    password: str
    client_ip: str


def _record_failed_login(
    db: Session,
    limiter: RateLimiter,
    attempt: LoginAttempt,
    actor: User | None,
) -> None:
    limiter.record_login_failure(attempt.username, attempt.client_ip)
    record_audit_event(
        db,
        actor=actor,
        actor_username_override=attempt.username,
        action="LOGIN",
        resource_type="auth",
        resource_id=attempt.username,
        outcome="FAILURE",
        detail={"reason": "invalid_credentials"},
    )
    db.commit()


def authenticate_user(
    db: Session,
    *,
    attempt: LoginAttempt,
    settings: Settings,
    limiter: RateLimiter,
) -> tuple[User, str, str]:
    """Validate credentials with constant-work dummy hashing and composite/global lockout."""
    limiter.check_login_allowed(attempt.username, attempt.client_ip)
    user = UserRepository(db).get_by_username(attempt.username)
    can_login = user is not None and user.is_active and user.role != "system"
    stored_hash = user.password_hash if (can_login and user is not None) else None
    if not verify_password(attempt.password, stored_hash) or user is None or not can_login:
        _record_failed_login(db, limiter, attempt, user if can_login else None)
        raise AuthenticationError("Invalid username or password.", code="INVALID_CREDENTIALS")

    limiter.record_login_success(attempt.username, attempt.client_ip)
    jwt_token = create_access_token(
        user_id=user.id,
        username=user.username,
        role=user.role,
        facility_id=user.facility_id,
        token_version=user.token_version,
        settings=settings,
    )
    csrf_token = generate_csrf_token()
    record_audit_event(
        db,
        actor=user,
        action="LOGIN",
        resource_type="auth",
        resource_id=user.username,
        outcome="SUCCESS",
        detail={"role": user.role},
    )
    db.commit()
    return user, jwt_token, csrf_token


def revoke_user_session(db: Session, user: User) -> None:
    """Bump token_version so all existing JWTs for this user are revoked server-side."""
    new_ver = UserRepository(db).bump_token_version(user)
    record_audit_event(
        db,
        actor=user,
        action="LOGOUT",
        resource_type="auth",
        resource_id=user.username,
        outcome="SUCCESS",
        detail={"token_version": new_ver},
    )
    db.commit()
