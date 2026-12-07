"""Focused one-behavior-per-test integration suite for API lifecycle and live constraints."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.core.config import Settings
from app.db.models import StockBatch, TransferProposal
from app.db.session import build_engine, create_session_factory
from app.main import create_app
from tests.conftest import login_client


def _generate_first_demo_proposal(client: TestClient, csrf: dict[str, str]) -> dict[str, Any]:
    gen = client.post("/api/v1/redistribution/generate", json={"scenario": "demo"}, headers=csrf)
    assert gen.status_code == 200
    proposals: list[dict[str, Any]] = gen.json()["proposals"]
    assert proposals
    return proposals[0]


@pytest.mark.integration
def test_auth_me_and_dashboard_expose_as_of_date_and_strict_csp(client: TestClient) -> None:
    """Authenticated user gets persisted as_of_date and strict CSP headers without unsafe-inline."""
    login_client(client, "officer_1")

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["as_of_date"] == "2026-06-30"

    dash = client.get("/api/v1/dashboard?scenario=demo")
    assert dash.status_code == 200
    assert dash.json()["kpis"]["medicines_at_risk"] >= 1
    assert "default-src 'self'" in dash.headers["content-security-policy"]
    assert "unsafe-inline" not in dash.headers["content-security-policy"]


@pytest.mark.integration
def test_redistribution_generate_attributes_system_optimizer_and_deduplicates(
    client: TestClient,
) -> None:
    """Optimizer generation assigns system_optimizer requester and deduplicates repeated calls."""
    csrf = login_client(client, "officer_1")

    gen1 = client.post("/api/v1/redistribution/generate", json={"scenario": "demo"}, headers=csrf)
    assert gen1.status_code == 200
    body1 = gen1.json()
    assert body1["created_count"] >= 1
    assert body1["proposals"][0]["proposal_source"] == "OPTIMIZER"
    assert body1["proposals"][0]["requested_by_username"] == "system_optimizer"

    gen2 = client.post("/api/v1/redistribution/generate", json={"scenario": "demo"}, headers=csrf)
    assert gen2.status_code == 200
    assert gen2.json()["created_count"] == 0
    assert gen2.json()["skipped_duplicates"] == body1["created_count"]


@pytest.mark.integration
def test_supply_officer_approves_and_completes_optimizer_transfer(client: TestClient) -> None:
    """Supply officer approves a system-generated proposal and completes simulated delivery."""
    csrf = login_client(client, "officer_1")
    prop_id = int(_generate_first_demo_proposal(client, csrf)["id"])

    approved = client.post(
        f"/api/v1/redistribution/proposals/{prop_id}/approve",
        json={"decision_note": "Verified shelf life and route"},
        headers=csrf,
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"

    completed = client.post(
        f"/api/v1/redistribution/proposals/{prop_id}/complete",
        json={"decision_note": "Simulated delivery receipt"},
        headers=csrf,
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "COMPLETED"


@pytest.mark.integration
def test_analytics_read_endpoints_return_expected_structures(client: TestClient) -> None:
    """Demo scenario, 60-day projection, expiry, insights, facilities, and medicines respond 200."""
    login_client(client, "officer_1")

    demo_view = client.get("/api/v1/demo/scenario")
    assert demo_view.status_code == 200
    fac_a_id = demo_view.json()["stockout_risks"][0]["facility_id"]
    med_x_id = demo_view.json()["stockout_risks"][0]["medicine_id"]

    proj = client.get(f"/api/v1/stockout-risk/{fac_a_id}/{med_x_id}/projection?scenario=demo")
    assert proj.status_code == 200
    assert len(proj.json()["projection"]) == 60

    assert client.get("/api/v1/expiry-risk?scenario=demo").status_code == 200
    assert client.get("/api/v1/insights?scenario=demo").status_code == 200
    assert len(client.get("/api/v1/facilities?scenario=demo").json()["items"]) == 3
    assert len(client.get("/api/v1/medicines").json()["items"]) >= 3


@pytest.mark.integration
def test_human_procurement_blocks_self_approval_and_allows_peer_approval(
    client: TestClient,
) -> None:
    """Human-created procurement proposal forbids creator self-approval but allows peer officer."""
    csrf1 = login_client(client, "officer_1")
    recs = client.get("/api/v1/procurement/recommendations?scenario=main").json()["items"]
    assert len(recs) >= 1
    first_rec = recs[0]

    created = client.post(
        "/api/v1/procurement/proposals",
        json={
            "scenario": "main",
            "facility_id": first_rec["facility_id"],
            "medicine_id": first_rec["medicine_id"],
        },
        headers=csrf1,
    )
    assert created.status_code == 201
    proc_id = created.json()["id"]

    self_approve = client.post(
        f"/api/v1/procurement/proposals/{proc_id}/approve",
        json={"decision_note": "Trying self-approval"},
        headers=csrf1,
    )
    assert self_approve.status_code == 403

    csrf2 = login_client(client, "officer_2")
    peer_approve = client.post(
        f"/api/v1/procurement/proposals/{proc_id}/approve",
        json={"decision_note": "Approved by peer supply officer"},
        headers=csrf2,
    )
    assert peer_approve.status_code == 200
    assert peer_approve.json()["status"] == "APPROVED"


@pytest.mark.integration
def test_audit_logs_capture_governance_events_and_demo_reset_clears_proposals(
    client: TestClient,
) -> None:
    """Audit log captures login, generate, approve, complete; demo reset restores clean slate."""
    csrf = login_client(client, "officer_1")
    prop_id = int(_generate_first_demo_proposal(client, csrf)["id"])
    assert (
        client.post(
            f"/api/v1/redistribution/proposals/{prop_id}/approve",
            json={"decision_note": "OK"},
            headers=csrf,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/redistribution/proposals/{prop_id}/complete",
            json={"decision_note": "Done"},
            headers=csrf,
        ).status_code
        == 200
    )

    audits = client.get("/api/v1/audit-logs?page_size=50")
    assert audits.status_code == 200
    actions = {item["action"] for item in audits.json()["items"]}
    assert {"LOGIN", "TRANSFER_GENERATE", "TRANSFER_APPROVED", "TRANSFER_COMPLETED"} <= actions

    reset = client.post("/api/v1/demo/reset", headers=csrf)
    assert reset.status_code == 200
    assert reset.json()["proposals"] == []


@pytest.mark.integration
def test_human_transfer_proposal_blocks_self_approval_and_self_rejection(
    client: TestClient,
) -> None:
    """Creator of a human transfer proposal cannot approve or reject their own proposal."""
    csrf1 = login_client(client, "officer_1")
    sample = _generate_first_demo_proposal(client, csrf1)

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


@pytest.mark.integration
def test_approve_expired_transfer_proposal_returns_409_proposal_expired(
    seeded_env: tuple[Settings, Path], client: TestClient
) -> None:
    """Approving a transfer proposal past its expiry date returns 409 PROPOSAL_EXPIRED."""
    cfg, _ = seeded_env
    csrf1 = login_client(client, "officer_1")
    sample = _generate_first_demo_proposal(client, csrf1)
    prop_id = int(sample["id"])

    engine = build_engine(cfg.database_url)
    try:
        with create_session_factory(engine)() as db:
            db.execute(
                update(TransferProposal)
                .where(TransferProposal.id == prop_id)
                .values(expires_on_date=cfg.simulation_as_of_date - timedelta(days=1))
            )
            db.commit()
    finally:
        engine.dispose()

    exp_resp = client.post(
        f"/api/v1/redistribution/proposals/{prop_id}/approve",
        json={"decision_note": "late approval"},
        headers=csrf1,
    )
    assert exp_resp.status_code == 409
    assert exp_resp.json()["code"] == "PROPOSAL_EXPIRED"


@pytest.mark.integration
def test_approve_with_stale_donor_stock_returns_409_constraint_violation(
    seeded_env: tuple[Settings, Path], client: TestClient
) -> None:
    """Live constraint re-validation on approve returns 409 when donor stock drops below safety."""
    cfg, _ = seeded_env
    csrf1 = login_client(client, "officer_1")
    sample = _generate_first_demo_proposal(client, csrf1)
    prop_id = int(sample["id"])

    engine = build_engine(cfg.database_url)
    try:
        with create_session_factory(engine)() as db:
            db.execute(
                update(StockBatch)
                .where(StockBatch.id == sample["batch_id"])
                .values(quantity_on_hand=1, version=StockBatch.version + 1)
            )
            db.commit()
    finally:
        engine.dispose()

    blocked = client.post(
        f"/api/v1/redistribution/proposals/{prop_id}/approve",
        json={"decision_note": "stale stock"},
        headers=csrf1,
    )
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "CONSTRAINT_VIOLATION"


@pytest.mark.integration
def test_concurrent_double_approval_race_allows_only_one(seeded_env: tuple[Settings, Path]) -> None:
    """Two simultaneous approvals on the same proposal produce one 200, one 409, single reserve."""
    cfg, _ = seeded_env
    setup_app = create_app(cfg)
    try:
        with TestClient(setup_app) as setup_client:
            csrf = login_client(setup_client, "officer_1")
            sample = _generate_first_demo_proposal(setup_client, csrf)
            prop_id = int(sample["id"])
            batch_id = int(sample["batch_id"])
            qty = int(sample["quantity"])
    finally:
        setup_app.state.container.engine.dispose()

    def _approve_worker(username: str) -> int:
        worker_app = create_app(cfg)
        try:
            with TestClient(worker_app) as worker_client:
                w_csrf = login_client(worker_client, username)
                resp = worker_client.post(
                    f"/api/v1/redistribution/proposals/{prop_id}/approve",
                    json={"decision_note": f"Race by {username}"},
                    headers=w_csrf,
                )
                return int(resp.status_code)
        finally:
            worker_app.state.container.engine.dispose()

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_approve_worker, "officer_1")
        f2 = pool.submit(_approve_worker, "officer_2")
        codes = sorted([f1.result(), f2.result()])

    assert codes == [200, 409], f"Expected [200, 409] in double-approval race, got {codes}"

    engine = build_engine(cfg.database_url)
    try:
        with create_session_factory(engine)() as db:
            batch = db.execute(select(StockBatch).where(StockBatch.id == batch_id)).scalar_one()
            assert batch.reserved_quantity == qty
    finally:
        engine.dispose()
