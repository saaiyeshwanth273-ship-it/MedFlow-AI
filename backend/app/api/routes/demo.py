"""Canonical A/B/C Demo Scenario routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import (
    get_container,
    get_current_user,
    get_db,
    require_csrf,
    require_supply_officer,
)
from app.db.models import User
from app.schemas.audit import DemoScenarioResponse
from app.services.demo_service import get_demo_scenario_view, reset_demo_scenario

router = APIRouter(prefix="/demo", tags=["demo"])


@router.get("/scenario", response_model=DemoScenarioResponse)
def get_demo(
    request: Request,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DemoScenarioResponse:
    """Return live predictions, expiry flags, proposals, & explanations for A/B/C x X/Y/Z."""
    return get_demo_scenario_view(db, get_container(request).analytics)


@router.post("/reset", response_model=DemoScenarioResponse)
def reset_demo(
    request: Request,
    actor: User = Depends(require_supply_officer),
    _csrf: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> DemoScenarioResponse:
    """Reset the canonical A/B/C demo scenario back to its initial seeded inventory."""
    container = get_container(request)
    return reset_demo_scenario(
        db, actor=actor, analytics=container.analytics, settings=container.settings
    )
