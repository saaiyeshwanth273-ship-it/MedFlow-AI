"""Authentication routes: login (httpOnly + CSRF cookies), logout (revocation), and me."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import (
    get_client_ip,
    get_container,
    get_current_user,
    get_db,
    require_csrf,
)
from app.core.config import Settings
from app.db.models import User
from app.repositories.inventory_repo import InventoryRepository
from app.schemas.auth import AuthMeResponse, LoginRequest, UserProfileResponse
from app.services.auth_service import LoginAttempt, authenticate_user, revoke_user_session

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_auth_cookies(response: Response, cfg: Settings, jwt_token: str, csrf_token: str) -> None:
    max_age = cfg.jwt_access_ttl_minutes * 60
    response.set_cookie(
        key=cfg.cookie_access_name,
        value=jwt_token,
        httponly=True,
        secure=cfg.cookie_secure,
        samesite="strict",
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=cfg.cookie_csrf_name,
        value=csrf_token,
        httponly=False,
        secure=cfg.cookie_secure,
        samesite="strict",
        max_age=max_age,
        path="/",
    )


@router.post("/login", response_model=UserProfileResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    """Authenticate user and issue httpOnly JWT cookie plus double-submit CSRF cookie."""
    container = get_container(request)
    cfg = container.settings
    attempt = LoginAttempt(
        username=payload.username,
        password=payload.password,
        client_ip=get_client_ip(request),
    )
    user, jwt_token, csrf_token = authenticate_user(
        db,
        attempt=attempt,
        settings=cfg,
        limiter=container.rate_limiter,
    )
    _set_auth_cookies(response, cfg, jwt_token, csrf_token)
    return UserProfileResponse(
        id=user.id,
        username=user.username,
        role=user.role,
        facility_id=user.facility_id,
        csrf_token=csrf_token,
    )


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    response: Response,
    current_user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    """Revoke current user session server-side (token_version++) and clear cookies."""
    container = get_container(request)
    cfg = container.settings
    revoke_user_session(db, current_user)
    response.delete_cookie(key=cfg.cookie_access_name, path="/")
    response.delete_cookie(key=cfg.cookie_csrf_name, path="/")


@router.get("/me", response_model=AuthMeResponse)
def auth_me(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuthMeResponse:
    """Return authenticated profile and persisted simulation as_of_date values."""
    container = get_container(request)
    inv_repo = InventoryRepository(db)
    main_meta = inv_repo.get_metadata("main")
    demo_meta = inv_repo.get_metadata("demo")
    csrf_cookie = request.cookies.get(container.settings.cookie_csrf_name)
    return AuthMeResponse(
        user=UserProfileResponse(
            id=current_user.id,
            username=current_user.username,
            role=current_user.role,
            facility_id=current_user.facility_id,
            csrf_token=csrf_cookie,
        ),
        as_of_date=main_meta.as_of_date,
        demo_as_of_date=demo_meta.as_of_date,
    )
