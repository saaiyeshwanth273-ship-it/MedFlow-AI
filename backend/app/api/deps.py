"""FastAPI dependencies for DB sessions, per-request DB auth, CSRF, and RBAC."""

from __future__ import annotations

from collections.abc import Callable, Generator
from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.rate_limit import RateLimiter
from app.core.security import decode_access_token, verify_csrf_token
from app.db.models import User
from app.repositories.user_repo import UserRepository
from app.services.analytics_service import AnalyticsService
from app.services.audit_service import record_audit_event


@dataclass
class AppContainer:
    """Application-scoped dependency container stored on app.state."""

    settings: Settings
    engine: Engine
    session_factory: sessionmaker[Session]
    rate_limiter: RateLimiter
    analytics: AnalyticsService


def get_container(request: Request) -> AppContainer:
    """Return the AppContainer bound to the active FastAPI app instance."""
    container: AppContainer = request.app.state.container
    return container


def get_db(request: Request) -> Generator[Session, None, None]:
    """Yield a managed SQLAlchemy session per HTTP request."""
    container = get_container(request)
    db = container.session_factory()
    try:
        yield db
    finally:
        db.close()


def get_client_ip(request: Request) -> str:
    """Return direct peer IP without trusting spoofable X-Forwarded-For headers."""
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    """Validate httpOnly JWT cookie AND load active User row from DB verifying token_version."""
    container = get_container(request)
    token = request.cookies.get(container.settings.cookie_access_name)
    if not token:
        raise AuthenticationError("Authentication required.", code="MISSING_TOKEN")

    claims = decode_access_token(token, container.settings)
    user = UserRepository(db).get_by_id(claims.user_id)
    if (
        user is None
        or not user.is_active
        or user.role == "system"
        or user.token_version != claims.token_version
    ):
        raise AuthenticationError("Session is no longer valid.", code="REVOKED_SESSION")
    return user


def require_csrf(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    """Require double-submit CSRF cookie + header match on all state-changing routes."""
    container = get_container(request)
    cookie_val = request.cookies.get(container.settings.cookie_csrf_name)
    header_val = request.headers.get(container.settings.csrf_header_name)
    if not verify_csrf_token(cookie_val, header_val):
        record_audit_event(
            db,
            actor=current_user,
            action="CSRF_DENIED",
            resource_type="http",
            resource_id=request.url.path,
            outcome="DENIED",
            detail={"method": request.method},
        )
        db.commit()
        raise AuthorizationError("Invalid or missing CSRF token.", code="CSRF_FAILED")
    return current_user


def require_roles(*allowed_roles: str) -> Callable[..., User]:
    """Dependency factory enforcing default-deny RBAC and auditing denied attempts."""

    def _checker(
        request: Request,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if current_user.role not in allowed_roles:
            record_audit_event(
                db,
                actor=current_user,
                action="ROLE_DENIED",
                resource_type="http",
                resource_id=request.url.path,
                outcome="DENIED",
                detail={"required": list(allowed_roles), "actual": current_user.role},
            )
            db.commit()
            raise AuthorizationError("Insufficient permissions for this action.")
        return current_user

    return _checker


require_supply_officer = require_roles("supply_officer")
require_planner_or_officer = require_roles("supply_officer", "facility_manager")
