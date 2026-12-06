"""Contract test verifying documented API routes in TRACEABILITY.md and README.md match OpenAPI."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.core.config import Settings
from app.main import create_app

REPO_ROOT = Path(__file__).resolve().parents[2]
_HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}
_ROUTE_RE = re.compile(r"`(GET|POST|PUT|PATCH|DELETE)\s+(/api/v1[^\s`?]*)`")


def _extract_openapi_routes(cfg: Settings) -> set[tuple[str, str]]:
    app = create_app(cfg)
    try:
        schema = app.openapi()
    finally:
        app.state.container.engine.dispose()
    routes: set[tuple[str, str]] = set()
    for path, ops in schema.get("paths", {}).items():
        if not path.startswith("/api/v1"):
            continue
        for method in ops:
            upper = str(method).upper()
            if upper in _HTTP_METHODS:
                routes.add((upper, str(path)))
    return routes


def _extract_doc_routes(doc_path: Path) -> set[tuple[str, str]]:
    text = doc_path.read_text(encoding="utf-8")
    return {(m.group(1), m.group(2)) for m in _ROUTE_RE.finditer(text)}


@pytest.mark.integration
def test_traceability_and_readme_api_routes_match_live_openapi(
    seeded_env: tuple[Settings, Path],
) -> None:
    """Fail if TRACEABILITY.md or README.md omits or drifts from any live OpenAPI /api/v1 route."""
    cfg, _ = seeded_env
    live_routes = _extract_openapi_routes(cfg)
    assert len(live_routes) >= 20

    for doc_name in ("TRACEABILITY.md", "README.md"):
        doc_routes = _extract_doc_routes(REPO_ROOT / doc_name)
        missing = sorted(live_routes - doc_routes)
        extra = sorted(doc_routes - live_routes)
        assert not missing and not extra, (
            f"API route drift in {doc_name}: missing={missing}, undocumented_or_stale={extra}"
        )
