"""Batch-hydrating serializers for TransferProposal and ProcurementProposal ORM rows."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    Facility,
    Medicine,
    ProcurementProposal,
    StockBatch,
    TransferProposal,
    User,
)
from app.schemas.analytics import EvidenceResponse
from app.schemas.procurement import ProcurementProposalResponse
from app.schemas.redistribution import TransferProposalResponse


def evidence_json_to_schema(raw_json: str) -> EvidenceResponse:
    """Parse stored explanation_json back into validated EvidenceResponse."""
    data: dict[str, Any] = json.loads(raw_json)
    return EvidenceResponse.model_validate(data)


def _fetch_lookup_maps(
    db: Session,
    fac_ids: set[int],
    med_ids: set[int],
    user_ids: set[int],
    batch_ids: set[int] | None = None,
) -> tuple[dict[int, str], dict[int, Medicine], dict[int, str], dict[int, str]]:
    fac_names = {
        f.id: f.name
        for f in db.execute(select(Facility).where(Facility.id.in_(fac_ids))).scalars().all()
    }
    med_map = {
        m.id: m
        for m in db.execute(select(Medicine).where(Medicine.id.in_(med_ids))).scalars().all()
    }
    usernames = {
        u.id: u.username
        for u in db.execute(select(User).where(User.id.in_(user_ids))).scalars().all()
    }
    batches = (
        {
            b.id: b.batch_code
            for b in db.execute(select(StockBatch).where(StockBatch.id.in_(batch_ids)))
            .scalars()
            .all()
        }
        if batch_ids
        else {}
    )
    return fac_names, med_map, usernames, batches


def _transfer_identity_fields(
    r: TransferProposal,
    fac_names: dict[int, str],
    med_map: dict[int, Medicine],
    usernames: dict[int, str],
    batch_codes: dict[int, str],
) -> dict[str, Any]:
    med = med_map.get(r.medicine_id)
    decided_name = usernames.get(r.decided_by_user_id) if r.decided_by_user_id is not None else None
    return {
        "id": r.id,
        "scenario_key": r.scenario_key,
        "from_facility_id": r.from_facility_id,
        "from_facility_name": fac_names.get(r.from_facility_id, f"Facility #{r.from_facility_id}"),
        "to_facility_id": r.to_facility_id,
        "to_facility_name": fac_names.get(r.to_facility_id, f"Facility #{r.to_facility_id}"),
        "medicine_id": r.medicine_id,
        "medicine_name": med.generic_name if med else f"Medicine #{r.medicine_id}",
        "unit": med.unit if med else "units",
        "batch_id": r.batch_id,
        "batch_code": batch_codes.get(r.batch_id, f"Batch #{r.batch_id}"),
        "requested_by_user_id": r.requested_by_user_id,
        "requested_by_username": usernames.get(r.requested_by_user_id, "unknown"),
        "decided_by_user_id": r.decided_by_user_id,
        "decided_by_username": decided_name,
    }


def _transfer_row_to_schema(
    r: TransferProposal,
    fac_names: dict[int, str],
    med_map: dict[int, Medicine],
    usernames: dict[int, str],
    batch_codes: dict[int, str],
) -> TransferProposalResponse:
    base = _transfer_identity_fields(r, fac_names, med_map, usernames, batch_codes)
    return TransferProposalResponse(
        **base,
        quantity=r.quantity,
        distance_km=r.distance_km,
        eta_hours=r.eta_hours,
        remaining_shelf_life_on_arrival_days=r.remaining_shelf_life_on_arrival_days,
        estimated_cost=r.estimated_cost,
        risk_before=r.risk_before,
        risk_after=r.risk_after,
        stockout_prob_before=r.stockout_prob_before,
        stockout_prob_after=r.stockout_prob_after,
        expiry_units_rescued=r.expiry_units_rescued,
        status=r.status,
        proposal_source=r.proposal_source,
        expires_on_date=r.expires_on_date,
        decision_note=r.decision_note,
        version=r.version,
        created_at_utc=r.created_at_utc,
        updated_at_utc=r.updated_at_utc,
        evidence=evidence_json_to_schema(r.explanation_json),
    )


def serialize_transfer_proposals(
    db: Session, rows: list[TransferProposal]
) -> list[TransferProposalResponse]:
    """Batch-hydrate related names for transfer proposals in 4 flat IN queries (zero N+1)."""
    if not rows:
        return []
    fac_ids = {r.from_facility_id for r in rows} | {r.to_facility_id for r in rows}
    med_ids = {r.medicine_id for r in rows}
    batch_ids = {r.batch_id for r in rows}
    user_ids = {r.requested_by_user_id for r in rows} | {
        r.decided_by_user_id for r in rows if r.decided_by_user_id is not None
    }
    fac_names, med_map, usernames, batch_codes = _fetch_lookup_maps(
        db, fac_ids, med_ids, user_ids, batch_ids
    )
    return [_transfer_row_to_schema(r, fac_names, med_map, usernames, batch_codes) for r in rows]


def _procurement_row_to_schema(
    r: ProcurementProposal,
    fac_names: dict[int, str],
    med_map: dict[int, Medicine],
    usernames: dict[int, str],
) -> ProcurementProposalResponse:
    med = med_map.get(r.medicine_id)
    decided_name = usernames.get(r.decided_by_user_id) if r.decided_by_user_id is not None else None
    return ProcurementProposalResponse(
        id=r.id,
        scenario_key=r.scenario_key,
        facility_id=r.facility_id,
        facility_name=fac_names.get(r.facility_id, f"Facility #{r.facility_id}"),
        medicine_id=r.medicine_id,
        medicine_name=med.generic_name if med else f"Medicine #{r.medicine_id}",
        unit=med.unit if med else "units",
        recommended_quantity=r.recommended_quantity,
        reorder_point=r.reorder_point,
        target_stock_level=r.target_stock_level,
        order_by_date=r.order_by_date,
        urgency=r.urgency,
        estimated_cost=r.estimated_cost,
        status=r.status,
        proposal_source=r.proposal_source,
        expires_on_date=r.expires_on_date,
        requested_by_user_id=r.requested_by_user_id,
        requested_by_username=usernames.get(r.requested_by_user_id, "unknown"),
        decided_by_user_id=r.decided_by_user_id,
        decided_by_username=decided_name,
        decision_note=r.decision_note,
        version=r.version,
        created_at_utc=r.created_at_utc,
        updated_at_utc=r.updated_at_utc,
        evidence=evidence_json_to_schema(r.explanation_json),
    )


def serialize_procurement_proposals(
    db: Session, rows: list[ProcurementProposal]
) -> list[ProcurementProposalResponse]:
    """Batch-hydrate related names for procurement proposals in 3 flat IN queries (zero N+1)."""
    if not rows:
        return []
    fac_ids = {r.facility_id for r in rows}
    med_ids = {r.medicine_id for r in rows}
    user_ids = {r.requested_by_user_id for r in rows} | {
        r.decided_by_user_id for r in rows if r.decided_by_user_id is not None
    }
    fac_names, med_map, usernames, _ = _fetch_lookup_maps(db, fac_ids, med_ids, user_ids)
    return [_procurement_row_to_schema(r, fac_names, med_map, usernames) for r in rows]
