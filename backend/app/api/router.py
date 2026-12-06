"""Top-level /api/v1 router assembly."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.routes import (
    audit,
    auth,
    dashboard,
    demo,
    expiry,
    health,
    insights,
    procurement,
    redistribution,
    stockout,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(dashboard.router)
api_router.include_router(stockout.router)
api_router.include_router(expiry.router)
api_router.include_router(redistribution.router)
api_router.include_router(procurement.router)
api_router.include_router(insights.router)
api_router.include_router(demo.router)
api_router.include_router(audit.router)
