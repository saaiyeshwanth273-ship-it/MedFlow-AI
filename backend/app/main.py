"""FastAPI application factory with strict CSP, security headers, rate limits, & SPA serving."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.deps import AppContainer
from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import MedFlowError, RateLimitError
from app.core.logging import configure_logging
from app.core.middleware import SecurityAndLimitsMiddleware, build_error_response
from app.core.rate_limit import RateLimiter
from app.db.session import build_engine, create_session_factory, init_db
from app.services.analytics_service import AnalyticsService

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_DEFAULT_SPA_DIST = _REPO_ROOT / "frontend" / "dist"


def _build_container(cfg: Settings) -> AppContainer:
    engine = build_engine(cfg.database_url)
    init_db(engine)
    limiter = RateLimiter(
        global_limit_per_min=cfg.global_rate_limit_per_min,
        login_max_attempts=cfg.login_max_attempts,
        login_username_max_attempts=cfg.login_username_max_attempts,
        login_lockout_seconds=cfg.login_lockout_seconds,
        login_ip_limit_per_min=cfg.login_ip_max_attempts_per_min,
    )
    return AppContainer(
        settings=cfg,
        engine=engine,
        session_factory=create_session_factory(engine),
        rate_limiter=limiter,
        analytics=AnalyticsService(),
    )


def _register_exception_handlers(app: FastAPI, logger: logging.Logger) -> None:
    @app.exception_handler(MedFlowError)
    async def _handle_medflow_error(_request: Request, exc: MedFlowError) -> JSONResponse:
        headers = (
            {"Retry-After": str(exc.retry_after_seconds)}
            if isinstance(exc, RateLimitError)
            else None
        )
        return build_error_response(exc.status_code, exc.code, exc.message, extra_headers=headers)

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(
        _request: Request, _exc: RequestValidationError
    ) -> JSONResponse:
        return build_error_response(
            422, "VALIDATION_ERROR", "Request payload failed schema validation."
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
        logger.exception("Unhandled route exception")
        return build_error_response(500, "INTERNAL_ERROR", "An unexpected error occurred.")


def _attach_middlewares(
    app: FastAPI, cfg: Settings, container: AppContainer, logger: logging.Logger
) -> None:
    if cfg.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cfg.cors_origin_list,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Content-Type", cfg.csrf_header_name, "X-Correlation-ID"],
        )
    app.add_middleware(
        SecurityAndLimitsMiddleware,
        settings=cfg,
        rate_limiter=container.rate_limiter,
        logger=logger,
    )


def create_app(
    settings: Settings | None = None,
    *,
    spa_dist_dir: Path | None = None,
) -> FastAPI:
    """Create a fully hardened FastAPI instance serving both /api/v1 and built frontend SPA."""
    cfg = settings or get_settings()
    logger = configure_logging()
    container = _build_container(cfg)

    @asynccontextmanager
    async def _lifespan(_application: FastAPI) -> AsyncIterator[None]:
        yield
        container.engine.dispose()

    app = FastAPI(
        title="MedFlow AI",
        version="1.0.0",
        docs_url="/docs" if cfg.docs_enabled else None,
        redoc_url="/redoc" if cfg.docs_enabled else None,
        openapi_url="/openapi.json" if cfg.docs_enabled else None,
        lifespan=_lifespan,
    )
    app.state.container = container
    _attach_middlewares(app, cfg, container, logger)
    _register_exception_handlers(app, logger)
    app.include_router(api_router)
    _mount_spa(app, spa_dist_dir or _DEFAULT_SPA_DIST)
    return app


def _mount_spa(app: FastAPI, dist_dir: Path) -> None:
    """Serve built frontend static assets and safe SPA fallback on the same origin."""
    assets_dir = dist_dir / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="spa-assets")
    resolved_dist = dist_dir.resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    def _spa_fallback(full_path: str) -> Response:
        if full_path.split("/", 1)[0] in {"api", "docs", "redoc", "openapi.json"}:
            return build_error_response(404, "NOT_FOUND", "Endpoint not found.")
        index_file = resolved_dist / "index.html"
        if not index_file.is_file():
            return build_error_response(
                404,
                "FRONTEND_NOT_BUILT",
                "Frontend bundle not built yet. Run `python scripts/tasks.py build-frontend`.",
            )
        if full_path:
            candidate = (resolved_dist / full_path).resolve()
            if candidate.is_file() and candidate.is_relative_to(resolved_dist):
                return FileResponse(candidate)
        return FileResponse(index_file)
