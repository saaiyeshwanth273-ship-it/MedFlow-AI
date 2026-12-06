"""Focused one-behavior-per-test integration suite for authentication, RBAC, BOLA, and headers."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.conftest import TEST_PASSWORDS, login_client


@pytest.mark.integration
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/dashboard",
        "/api/v1/stockout-risk",
        "/api/v1/expiry-risk",
        "/api/v1/redistribution/proposals",
        "/api/v1/procurement/recommendations",
        "/api/v1/insights",
        "/api/v1/demo/scenario",
        "/api/v1/audit-logs",
        "/api/v1/auth/me",
    ],
)
def test_unauthenticated_request_denied_on_protected_endpoint(
    client: TestClient, path: str
) -> None:
    """Every protected API route enforces default-deny 401 when unauthenticated."""
    assert client.get(path).status_code == 401


@pytest.mark.integration
def test_forged_expired_and_alg_none_jwt_cookies_are_rejected(
    seeded_env: tuple[Settings, Path], client: TestClient
) -> None:
    """Expired, alg=none, and tampered JWT cookies are rejected with 401."""
    cfg, _ = seeded_env
    expired_jwt = jwt.encode(
        {
            "sub": "2",
            "usr": "officer_1",
            "role": "supply_officer",
            "fid": None,
            "tv": 1,
            "jti": "x",
            "iss": cfg.jwt_issuer,
            "aud": cfg.jwt_audience,
            "iat": int((datetime.now(UTC) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(UTC) - timedelta(hours=1)).timestamp()),
        },
        cfg.jwt_secret_key,
        algorithm="HS256",
    )
    for bad_token in [
        expired_jwt,
        "eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0.eyJzdWIiOiIyIn0.",
        "tampered.token.value",
    ]:
        client.cookies.set(cfg.cookie_access_name, bad_token)
        assert client.get("/api/v1/dashboard").status_code == 401
    client.cookies.clear()


@pytest.mark.integration
def test_login_sets_samesite_strict_and_httponly_cookies(client: TestClient) -> None:
    """Login sets SameSite=Strict on both auth and CSRF cookies and HttpOnly on access cookie."""
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": "officer_1", "password": TEST_PASSWORDS["officer_1"]},
    )
    assert resp.status_code == 200
    set_cookies = resp.headers.get_list("set-cookie")
    access_cookie = next(c for c in set_cookies if c.startswith("medflow_access="))
    csrf_cookie = next(c for c in set_cookies if c.startswith("medflow_csrf="))
    assert "httponly" in access_cookie.lower()
    assert "samesite=strict" in access_cookie.lower()
    assert "samesite=strict" in csrf_cookie.lower()


@pytest.mark.integration
def test_login_mass_assignment_extra_field_returns_422(client: TestClient) -> None:
    """Pydantic extra='forbid' rejects unexpected fields such as role escalation attempts."""
    resp = client.post(
        "/api/v1/auth/login",
        json={
            "username": "officer_1",
            "password": TEST_PASSWORDS["officer_1"],
            "role": "supply_officer",
        },
    )
    assert resp.status_code == 422


@pytest.mark.integration
def test_login_unknown_user_returns_generic_401(client: TestClient) -> None:
    """Unknown usernames execute the dummy-hash path and return a generic 401 error."""
    resp = client.post(
        "/api/v1/auth/login", json={"username": "nonexistent_user", "password": "wrong"}
    )
    assert resp.status_code == 401


@pytest.mark.integration
def test_viewer_role_is_denied_on_mutations_and_audit_logs(client: TestClient) -> None:
    """Read-only viewer role receives 403 on audit logs, optimizer generation, and demo reset."""
    viewer_csrf = login_client(client, "viewer_1")
    assert client.get("/api/v1/audit-logs").status_code == 403
    assert (
        client.post(
            "/api/v1/redistribution/generate", json={"scenario": "demo"}, headers=viewer_csrf
        ).status_code
        == 403
    )
    assert client.post("/api/v1/demo/reset", headers=viewer_csrf).status_code == 403


@pytest.mark.integration
def test_missing_csrf_header_is_rejected_on_state_changing_endpoint(client: TestClient) -> None:
    """POST mutation without X-CSRF-Token double-submit header returns 403."""
    login_client(client, "viewer_1")
    assert client.post("/api/v1/auth/logout").status_code == 403


@pytest.mark.integration
def test_logout_revokes_jwt_immediately_via_token_version(
    seeded_env: tuple[Settings, Path], client: TestClient
) -> None:
    """Replaying a previously valid JWT cookie after logout fails with 401."""
    cfg, _ = seeded_env
    csrf = login_client(client, "officer_1")
    saved_cookie = client.cookies.get(cfg.cookie_access_name)
    assert saved_cookie is not None
    assert client.post("/api/v1/auth/logout", headers=csrf).status_code == 204
    client.cookies.set(cfg.cookie_access_name, saved_cookie)
    assert client.get("/api/v1/auth/me").status_code == 401
    client.cookies.clear()


@pytest.mark.integration
def test_facility_manager_bola_idor_blocked_for_other_facilities(client: TestClient) -> None:
    """Facility manager receives 403 when attempting to request procurement for another facility."""
    mgr_csrf = login_client(client, "manager_a")
    own_fid = client.get("/api/v1/auth/me").json()["user"]["facility_id"]
    recs = client.get("/api/v1/procurement/recommendations?scenario=main").json()["items"]
    other_rec = next(r for r in recs if r["facility_id"] != own_fid)
    bola = client.post(
        "/api/v1/procurement/proposals",
        json={
            "scenario": "main",
            "facility_id": other_rec["facility_id"],
            "medicine_id": other_rec["medicine_id"],
        },
        headers=mgr_csrf,
    )
    assert bola.status_code == 403


@pytest.mark.integration
def test_sql_and_xss_payloads_handled_safely_in_search(client: TestClient) -> None:
    """SQLi and XSS payloads in query strings execute safely via parameterized ORM queries."""
    login_client(client, "officer_1")
    inj = client.get("/api/v1/stockout-risk", params={"search": "'; DROP TABLE users; -- <script>"})
    assert inj.status_code == 200
    assert inj.json()["items"] == []


@pytest.mark.integration
def test_oversized_request_payload_returns_413(client: TestClient) -> None:
    """Request body exceeding 1 MiB limit is rejected with 413 Payload Too Large."""
    csrf = login_client(client, "officer_1")
    huge = {"scenario": "main", "pad": "A" * 1_100_000}
    assert (
        client.post("/api/v1/redistribution/generate", json=huge, headers=csrf).status_code == 413
    )


@pytest.mark.integration
def test_production_disables_docs_sets_hsts_and_omits_cors_by_default(
    seeded_env: tuple[Settings, Path],
) -> None:
    """Production mode disables OpenAPI docs, sends HSTS, and does not enable cross-origin CORS."""
    _, db_path = seeded_env
    prod_cfg = Settings(
        app_env="production",
        jwt_secret_key="p" * 48,
        database_url=f"sqlite:///{db_path.as_posix()}",
    )
    assert prod_cfg.cors_origin_list == []
    prod_app = create_app(prod_cfg)
    try:
        with TestClient(prod_app) as prod_client:
            assert prod_client.get("/docs").status_code == 404
            assert prod_client.get("/redoc").status_code == 404
            assert prod_client.get("/openapi.json").status_code == 404
            health = prod_client.get("/api/v1/health", headers={"Origin": "https://evil.example"})
            assert health.status_code == 200
            assert "strict-transport-security" in health.headers
            assert "access-control-allow-origin" not in health.headers
    finally:
        prod_app.state.container.engine.dispose()


@pytest.mark.integration
def test_composite_username_ip_lockout_returns_429_with_retry_after(
    seeded_env: tuple[Settings, Path],
) -> None:
    """Repeated failed logins for (username, IP) trigger 429 with Retry-After header."""
    _, db_path = seeded_env
    cfg = Settings(
        app_env="production",
        jwt_secret_key="p" * 48,
        database_url=f"sqlite:///{db_path.as_posix()}",
        login_max_attempts=3,
        login_lockout_seconds=120,
    )
    app = create_app(cfg)
    try:
        with TestClient(app) as c:
            for _ in range(3):
                r = c.post("/api/v1/auth/login", json={"username": "viewer_1", "password": "wrong"})
                assert r.status_code == 401
            locked = c.post(
                "/api/v1/auth/login",
                json={"username": "viewer_1", "password": TEST_PASSWORDS["viewer_1"]},
            )
            assert locked.status_code == 429
            assert "retry-after" in locked.headers
    finally:
        app.state.container.engine.dispose()


@pytest.mark.integration
def test_per_username_global_lockout_blocks_distributed_ip_stuffing(
    seeded_env: tuple[Settings, Path],
) -> None:
    """Failed logins spread across distinct client IPs trigger the per-username global cap."""
    _, db_path = seeded_env
    cfg = Settings(
        app_env="development",
        jwt_secret_key="d" * 48,
        database_url=f"sqlite:///{db_path.as_posix()}",
        login_max_attempts=5,
        login_username_max_attempts=3,
        login_lockout_seconds=120,
    )
    app = create_app(cfg)
    try:
        with TestClient(app) as c:
            # Record failures from three distinct simulated IPs directly against the app limiter
            limiter = app.state.container.rate_limiter
            for ip in ("10.0.0.1", "10.0.0.2", "10.0.0.3"):
                limiter.record_login_failure("viewer_1", ip)
            # Even from a fourth fresh IP with the real password, login MUST return 429
            blocked = c.post(
                "/api/v1/auth/login",
                json={"username": "viewer_1", "password": TEST_PASSWORDS["viewer_1"]},
            )
            assert blocked.status_code == 429
            assert "retry-after" in blocked.headers
    finally:
        app.state.container.engine.dispose()
