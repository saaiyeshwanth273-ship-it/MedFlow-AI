"""Integration flows, negative security tests, live re-validation, and approval race tests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.core.config import Settings
from app.db.models import StockBatch, TransferProposal
from app.db.session import build_engine, create_session_factory
from app.main import create_app
from tests.conftest import TEST_PASSWORDS, login_client


@pytest.mark.integration
def test_full_api_lifecycle_dedupe_and_procurement_flow(client: TestClient) -> None:
    """Exercise full flow: login, dashboard, dedupe generate, approve, complete, procurement."""
    csrf = login_client(client, "officer_1")

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["as_of_date"] == "2026-06-30"

    dash = client.get("/api/v1/dashboard?scenario=demo")
    assert dash.status_code == 200
    assert dash.json()["kpis"]["medicines_at_risk"] >= 1
    assert "default-src 'self'" in dash.headers["content-security-policy"]
    assert "unsafe-inline" not in dash.headers["content-security-policy"]

    # First generate creates optimizer proposals attributed to system_optimizer
    gen1 = client.post("/api/v1/redistribution/generate", json={"scenario": "demo"}, headers=csrf)
    assert gen1.status_code == 200
    body1 = gen1.json()
    assert body1["created_count"] >= 1
    assert body1["proposals"][0]["proposal_source"] == "OPTIMIZER"
    assert body1["proposals"][0]["requested_by_username"] == "system_optimizer"

    # Repeated generate MUST deduplicate and create 0 duplicates
    gen2 = client.post("/api/v1/redistribution/generate", json={"scenario": "demo"}, headers=csrf)
    assert gen2.status_code == 200
    assert gen2.json()["created_count"] == 0
    assert gen2.json()["skipped_duplicates"] == body1["created_count"]

    # Supply officer CAN approve system-generated proposal (not self-approval)
    prop_id = body1["proposals"][0]["id"]
    approved = client.post(
        f"/api/v1/redistribution/proposals/{prop_id}/approve",
        json={"decision_note": "Verified shelf life and route"},
        headers=csrf,
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"

    # Simulated completion moves reserved stock to receiver and updates KPIs
    completed = client.post(
        f"/api/v1/redistribution/proposals/{prop_id}/complete",
        json={"decision_note": "Simulated delivery receipt"},
        headers=csrf,
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "COMPLETED"

    # Stockout projection chart endpoint + expiry + insights + demo scenario + audit logs
    demo_view = client.get("/api/v1/demo/scenario")
    assert demo_view.status_code == 200
    fac_a_id = demo_view.json()["stockout_risks"][0]["facility_id"]
    med_x_id = demo_view.json()["stockout_risks"][0]["medicine_id"]

    proj = client.get(f"/api/v1/stockout-risk/{fac_a_id}/{med_x_id}/projection?scenario=demo")
    assert proj.status_code == 200
    assert len(proj.json()["projection"]) == 60

    assert client.get("/api/v1/expiry-risk?scenario=demo").status_code == 200
    assert client.get("/api/v1/insights?scenario=demo").status_code == 200

    # Procurement recommendation -> officer_1 creates human proposal -> officer_2 approves
    recs = client.get("/api/v1/procurement/recommendations?scenario=main").json()["items"]
    assert len(recs) >= 1
    first_rec = recs[0]
    p_create = client.post(
        "/api/v1/procurement/proposals",
        json={
            "scenario": "main",
            "facility_id": first_rec["facility_id"],
            "medicine_id": first_rec["medicine_id"],
        },
        headers=csrf,
    )
    assert p_create.status_code == 201
    proc_id = p_create.json()["id"]

    # Self-approval by officer_1 on HUMAN procurement proposal is BLOCKED (403)
    self_approve = client.post(
        f"/api/v1/procurement/proposals/{proc_id}/approve",
        json={"decision_note": "Trying self-approval"},
        headers=csrf,
    )
    assert self_approve.status_code == 403

    # Second supply officer approves successfully
    csrf2 = login_client(client, "officer_2")
    p_approved = client.post(
        f"/api/v1/procurement/proposals/{proc_id}/approve",
        json={"decision_note": "Approved by peer supply officer"},
        headers=csrf2,
    )
    assert p_approved.status_code == 200
    assert p_approved.json()["status"] == "APPROVED"

    # Audit log captures login, generate, approve, complete, self-approval denial
    audits = client.get("/api/v1/audit-logs?page_size=50")
    assert audits.status_code == 200
    actions = {item["action"] for item in audits.json()["items"]}
    assert {
        "LOGIN",
        "TRANSFER_GENERATE",
        "TRANSFER_APPROVED",
        "TRANSFER_COMPLETED",
        "SELF_APPROVAL_DENIED",
    } <= actions

    # Demo reset restores initial stock
    reset = client.post("/api/v1/demo/reset", headers=csrf2)
    assert reset.status_code == 200
    assert reset.json()["proposals"] == []


@pytest.mark.integration
def test_negative_security_auth_rbac_bola_csrf_jwt_mass_assignment(
    seeded_env: tuple[Settings, Path], client: TestClient
) -> None:
    """Negative security battery covering 401, 403 RBAC/BOLA/CSRF, 422 mass assignment, 413, JWT."""
    cfg, _ = seeded_env

    # 1. Default-deny unauthenticated checks
    for path in [
        "/api/v1/dashboard",
        "/api/v1/stockout-risk",
        "/api/v1/expiry-risk",
        "/api/v1/redistribution/proposals",
        "/api/v1/procurement/recommendations",
        "/api/v1/insights",
        "/api/v1/demo/scenario",
        "/api/v1/audit-logs",
        "/api/v1/auth/me",
    ]:
        assert client.get(path).status_code == 401

    # 2. Forged / expired / alg=none JWT cookies rejected (401)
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

    # 3. Mass assignment forbidden (extra="forbid" -> 422)
    resp_mass = client.post(
        "/api/v1/auth/login",
        json={
            "username": "officer_1",
            "password": TEST_PASSWORDS["officer_1"],
            "role": "supply_officer",
        },
    )
    assert resp_mass.status_code == 422

    # 4. Unknown user dummy-hash path returns generic 401
    bad_user = client.post(
        "/api/v1/auth/login", json={"username": "nonexistent_user", "password": "wrong"}
    )
    assert bad_user.status_code == 401

    # 5. Viewer role denied on mutations & audit log (403)
    viewer_csrf = login_client(client, "viewer_1")
    assert client.get("/api/v1/audit-logs").status_code == 403
    assert (
        client.post(
            "/api/v1/redistribution/generate", json={"scenario": "demo"}, headers=viewer_csrf
        ).status_code
        == 403
    )
    assert client.post("/api/v1/demo/reset", headers=viewer_csrf).status_code == 403

    # 6. Missing CSRF header on state-changing endpoint -> 403
    assert client.post("/api/v1/auth/logout").status_code == 403

    # 7. Server-side JWT revocation via token_version on logout
    officer_csrf = login_client(client, "officer_1")
    saved_cookie = client.cookies.get(cfg.cookie_access_name)
    assert saved_cookie is not None
    assert client.post("/api/v1/auth/logout", headers=officer_csrf).status_code == 204
    # Replaying old JWT cookie after logout MUST fail with 401!
    client.cookies.set(cfg.cookie_access_name, saved_cookie)
    assert client.get("/api/v1/auth/me").status_code == 401
    client.cookies.clear()

    # 8. BOLA/IDOR: facility_manager cannot request procurement/transfer for another facility
    mgr_csrf = login_client(client, "manager_a")
    mgr_me = client.get("/api/v1/auth/me").json()["user"]
    own_fid = mgr_me["facility_id"]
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

    # 9. SQL/XSS injection strings safely handled without errors
    inj = client.get("/api/v1/stockout-risk", params={"search": "'; DROP TABLE users; -- <script>"})
    assert inj.status_code == 200
    assert inj.json()["items"] == []

    # 10. Oversized payload (> 1 MiB) -> 413 Payload Too Large
    huge = {"scenario": "main", "pad": "A" * (1_100_000)}
    big_resp = client.post("/api/v1/redistribution/generate", json=huge, headers=mgr_csrf)
    assert big_resp.status_code == 413


@pytest.mark.integration
def test_login_lockout_and_production_docs_disabled(seeded_env: tuple[Settings, Path]) -> None:
    """Composite (username, IP) login lockout returns 429; production mode disables /docs."""
    cfg, db_path = seeded_env
    prod_cfg = Settings(
        app_env="production",
        jwt_secret_key="p" * 48,
        database_url=f"sqlite:///{db_path.as_posix()}",
        login_max_attempts=3,
        login_lockout_seconds=120,
    )
    prod_app = create_app(prod_cfg)
    with TestClient(prod_app) as prod_client:
        assert prod_client.get("/docs").status_code == 404
        assert prod_client.get("/redoc").status_code == 404
        assert prod_client.get("/openapi.json").status_code == 404
        health = prod_client.get("/api/v1/health")
        assert health.status_code == 200
        assert "strict-transport-security" in health.headers

        for _ in range(3):
            r = prod_client.post(
                "/api/v1/auth/login", json={"username": "viewer_1", "password": "wrong"}
            )
            assert r.status_code == 401
        locked = prod_client.post(
            "/api/v1/auth/login",
            json={"username": "viewer_1", "password": TEST_PASSWORDS["viewer_1"]},
        )
        assert locked.status_code == 429
        assert "retry-after" in locked.headers


@pytest.mark.integration
def test_live_revalidation_expiry_and_self_approval_on_human_transfer(
    seeded_env: tuple[Settings, Path], client: TestClient
) -> None:
    """Approve/complete re-validate live constraints & expiry (409); human self-approval fails."""
    cfg, _ = seeded_env
    csrf1 = login_client(client, "officer_1")

    # Generate demo proposals to identify a valid B->A batch & quantity
    gen = client.post(
        "/api/v1/redistribution/generate", json={"scenario": "demo"}, headers=csrf1
    ).json()
    sample = gen["proposals"][0]

    # Create a HUMAN transfer proposal by officer_1 on same batch with qty=5
    human = client.post(
        "/api/v1/redistribution/proposals",
        json={
            "scenario": "demo",
            "from_facility_id": sample["from_facility_id"],
            "to_facility_id": sample["to_facility_id"],
            "medicine_id": sample["medicine_id"],
            "batch_id": sample["batch_id"],
            "quantity": 5,
        },
        headers=csrf1,
    )
    assert human.status_code == 201
    human_id = human.json()["id"]

    # officer_1 CANNOT self-approve or self-reject HUMAN proposal
    assert (
        client.post(
            f"/api/v1/redistribution/proposals/{human_id}/approve",
            json={"decision_note": "self"},
            headers=csrf1,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/redistribution/proposals/{human_id}/reject",
            json={"decision_note": "self reject reason"},
            headers=csrf1,
        ).status_code
        == 403
    )

    # officer_2 tries approving an expired proposal -> 409 PROPOSAL_EXPIRED
    engine = build_engine(cfg.database_url)
    sf = create_session_factory(engine)
    with sf() as db:
        db.execute(
            update(TransferProposal)
            .where(TransferProposal.id == human_id)
            .values(expires_on_date=cfg.simulation_as_of_date - timedelta(days=1))
        )
        db.commit()

    csrf2 = login_client(client, "officer_2")
    exp_resp = client.post(
        f"/api/v1/redistribution/proposals/{human_id}/approve",
        json={"decision_note": "late approval"},
        headers=csrf2,
    )
    assert exp_resp.status_code == 409
    assert exp_resp.json()["code"] == "PROPOSAL_EXPIRED"

    # Mutate donor batch stock down to 1 unit after proposal generation -> live approve fails 409
    opt_id = sample["id"]
    with sf() as db:
        db.execute(
            update(StockBatch)
            .where(StockBatch.id == sample["batch_id"])
            .values(quantity_on_hand=1, version=StockBatch.version + 1)
        )
        db.commit()
    engine.dispose()

    blocked = client.post(
        f"/api/v1/redistribution/proposals/{opt_id}/approve",
        json={"decision_note": "stale stock"},
        headers=csrf2,
    )
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "CONSTRAINT_VIOLATION"


@pytest.mark.integration
def test_concurrent_double_approval_race_allows_only_one(seeded_env: tuple[Settings, Path]) -> None:
    """Two simultaneous approvals on the same proposal produce exactly one 200 and one 409."""
    cfg, _ = seeded_env
    app = create_app(cfg)
    with TestClient(app) as setup_client:
        csrf = login_client(setup_client, "officer_1")
        gen = setup_client.post(
            "/api/v1/redistribution/generate", json={"scenario": "demo"}, headers=csrf
        ).json()
        prop_id: int = gen["proposals"][0]["id"]
        batch_id: int = gen["proposals"][0]["batch_id"]
        qty: int = gen["proposals"][0]["quantity"]

    def _approve_worker(username: str) -> int:
        with TestClient(app) as worker_client:
            w_csrf = login_client(worker_client, username)
            resp = worker_client.post(
                f"/api/v1/redistribution/proposals/{prop_id}/approve",
                json={"decision_note": f"Race by {username}"},
                headers=w_csrf,
            )
            return resp.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_approve_worker, "officer_1")
        f2 = pool.submit(_approve_worker, "officer_2")
        codes = sorted([f1.result(), f2.result()])

    assert codes == [200, 409], f"Expected [200, 409] in double-approval race, got {codes}"

    # Verify donor batch reserved_quantity was incremented EXACTLY once (never double-allocated)
    engine = build_engine(cfg.database_url)
    sf = create_session_factory(engine)
    with sf() as db:
        batch = db.execute(select(StockBatch).where(StockBatch.id == batch_id)).scalar_one()
        assert batch.reserved_quantity == qty
    engine.dispose()
