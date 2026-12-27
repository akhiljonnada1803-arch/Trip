from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.audit import record_audit
from app.db import for_update, get_db
from app.finance import compute_commitment_status
from app.models import Commitment, CommitmentParticipant, Contribution, User, new_uuid
from app.schemas import (
    CommitmentCreateRequest,
    CommitmentOut,
    CommitmentParticipantOut,
    CommitmentStatusRequest,
    ContributionCreateRequest,
    ContributionOut,
    ContributionRefundRequest,
)
from app.security import get_current_user, require_trip_member, require_trip_organizer
from app.services import _recon_status, assert_trip_participants, contribution_to_out, user_name_map

router = APIRouter(prefix="/trips/{trip_id}", tags=["commitments"])


def _commitment_to_out(db: Session, c: Commitment) -> CommitmentOut:
    contributed_by_user: dict[str, int] = defaultdict(int)
    total_contributed = 0
    for ctr in c.contributions:
        if ctr.status != "refunded":
            contributed_by_user[ctr.contributor_id] += ctr.amount_paise
            total_contributed += ctr.amount_paise
    uids = {p.user_id for p in c.participants}
    names = user_name_map(db, uids)
    return CommitmentOut(
        id=c.id,
        trip_id=c.trip_id,
        description=c.description,
        expected_amount_paise=c.expected_amount_paise,
        total_required_advance_paise=sum(p.required_advance_paise for p in c.participants),
        total_contributed_paise=total_contributed,
        currency=c.currency,
        expected_date=c.expected_date,
        status=c.status,
        created_by=c.created_by,
        participants=[
            CommitmentParticipantOut(
                user_id=p.user_id,
                full_name=names.get(p.user_id, "Unknown"),
                expected_share_paise=p.expected_share_paise,
                required_advance_paise=p.required_advance_paise,
                contributed_paise=contributed_by_user[p.user_id],
            )
            for p in sorted(c.participants, key=lambda x: x.user_id)
        ],
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


def _refresh_commitment_status(db: Session, commitment: Commitment) -> None:
    total = (
        sum(
            c.amount_paise
            for c in db.query(Contribution)
            .filter(Contribution.commitment_id == commitment.id, Contribution.status != "refunded")
            .all()
        )
    )
    commitment.status = compute_commitment_status(
        commitment.status, commitment.expected_amount_paise, total
    )


@router.get("/commitments", response_model=list[CommitmentOut])
def list_commitments(
    trip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CommitmentOut]:
    require_trip_member(db, trip_id, user.id)
    rows = (
        db.query(Commitment)
        .options(joinedload(Commitment.participants), joinedload(Commitment.contributions))
        .filter(Commitment.trip_id == trip_id)
        .order_by(Commitment.expected_date.asc(), Commitment.created_at.desc())
        .all()
    )
    return [_commitment_to_out(db, c) for c in rows]


@router.post("/commitments", response_model=CommitmentOut, status_code=status.HTTP_201_CREATED)
def create_commitment(
    trip_id: str,
    payload: CommitmentCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CommitmentOut:
    require_trip_organizer(db, trip_id, user.id)
    p_ids = [p.user_id for p in payload.participants]
    if len(set(p_ids)) != len(p_ids):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Duplicate participants.")
    assert_trip_participants(db, trip_id, set(p_ids), active_only=True)
    expected_total = sum(p.expected_share_paise for p in payload.participants)
    if expected_total <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Total expected amount must be > 0."
        )
    commitment = Commitment(
        id=payload.id or new_uuid(),
        trip_id=trip_id,
        description=payload.description.strip(),
        expected_amount_paise=expected_total,
        currency=payload.currency.upper(),
        expected_date=payload.expected_date,
        status="planned",
        created_by=user.id,
    )
    for p in payload.participants:
        commitment.participants.append(
            CommitmentParticipant(
                user_id=p.user_id,
                expected_share_paise=p.expected_share_paise,
                required_advance_paise=p.required_advance_paise,
            )
        )
    db.add(commitment)
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="commitment",
        entity_id=commitment.id,
        action="created",
        actor_id=user.id,
        new_value={"description": commitment.description, "expected_amount_paise": expected_total},
    )
    db.commit()
    db.refresh(commitment)
    return _commitment_to_out(db, commitment)


@router.patch("/commitments/{commitment_id}/status", response_model=CommitmentOut)
def update_commitment_status(
    trip_id: str,
    commitment_id: str,
    payload: CommitmentStatusRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CommitmentOut:
    require_trip_organizer(db, trip_id, user.id)
    commitment = (
        db.query(Commitment)
        .options(joinedload(Commitment.participants), joinedload(Commitment.contributions))
        .filter(Commitment.id == commitment_id, Commitment.trip_id == trip_id)
        .first()
    )
    if not commitment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commitment not found.")
    prev = commitment.status
    commitment.status = payload.status
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="commitment",
        entity_id=commitment.id,
        action="status_changed",
        actor_id=user.id,
        reason=payload.reason,
        previous_value={"status": prev},
        new_value={"status": payload.status},
    )
    db.commit()
    db.refresh(commitment)
    return _commitment_to_out(db, commitment)


@router.get("/contributions", response_model=list[ContributionOut])
def list_contributions(
    trip_id: str,
    commitment_id: str | None = None,
    advance_type: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ContributionOut]:
    require_trip_member(db, trip_id, user.id)
    q = db.query(Contribution).filter(Contribution.trip_id == trip_id)
    if commitment_id:
        q = q.filter(Contribution.commitment_id == commitment_id)
    if advance_type:
        q = q.filter(Contribution.advance_type == advance_type)
    rows = q.order_by(Contribution.contribution_date.desc(), Contribution.created_at.desc()).all()
    names = user_name_map(db, {r.contributor_id for r in rows})
    return [contribution_to_out(r, names) for r in rows]


@router.post("/contributions", response_model=ContributionOut, status_code=status.HTTP_201_CREATED)
def record_contribution(
    trip_id: str,
    payload: ContributionCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContributionOut:
    require_trip_member(db, trip_id, user.id)
    if payload.idempotency_key:
        existing = (
            db.query(Contribution)
            .filter(Contribution.idempotency_key == payload.idempotency_key)
            .first()
        )
        if existing:
            names = user_name_map(db, {existing.contributor_id})
            return contribution_to_out(existing, names)

    check_ids = {payload.contributor_id}
    if payload.receiver_id:
        check_ids.add(payload.receiver_id)
    assert_trip_participants(db, trip_id, check_ids, active_only=True)

    commitment = None
    if payload.commitment_id:
        commitment = (
            db.query(Commitment)
            .filter(Commitment.id == payload.commitment_id, Commitment.trip_id == trip_id)
            .first()
        )
        if not commitment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commitment not found.")

    ctr = Contribution(
        id=payload.id or new_uuid(),
        trip_id=trip_id,
        commitment_id=payload.commitment_id,
        contributor_id=payload.contributor_id,
        receiver_id=payload.receiver_id,
        amount_paise=payload.amount_paise,
        advance_type=payload.advance_type,
        provider_name=payload.provider_name.strip() if payload.provider_name else None,
        reconciled_paise=0,
        refunded_paise=0,
        reconciliation_status="unreconciled",
        contribution_date=payload.contribution_date,
        payment_reference=payload.payment_reference,
        status="recorded",
        idempotency_key=payload.idempotency_key,
        created_by=user.id,
    )
    db.add(ctr)
    db.flush()
    if commitment:
        _refresh_commitment_status(db, commitment)
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="contribution",
        entity_id=ctr.id,
        action="created",
        actor_id=user.id,
        new_value={
            "commitment_id": ctr.commitment_id,
            "contributor_id": ctr.contributor_id,
            "advance_type": ctr.advance_type,
            "provider_name": ctr.provider_name,
            "amount_paise": ctr.amount_paise,
        },
    )
    db.commit()
    db.refresh(ctr)
    names = user_name_map(db, {ctr.contributor_id})
    return contribution_to_out(ctr, names)


@router.post("/contributions/{contribution_id}/refund", response_model=ContributionOut)
def refund_contribution(
    trip_id: str,
    contribution_id: str,
    payload: ContributionRefundRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContributionOut:
    membership = require_trip_member(db, trip_id, user.id)
    ctr = for_update(
        db, db.query(Contribution).filter(Contribution.id == contribution_id, Contribution.trip_id == trip_id)
    ).first()
    if not ctr:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Advance/contribution not found.")
    if ctr.contributor_id != user.id and membership.role != "organizer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to refund this advance.")
    refundable = ctr.amount_paise - ctr.reconciled_paise - ctr.refunded_paise
    if payload.amount_paise > refundable:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Refund exceeds unreconciled advance balance ({refundable} paise).",
        )
    ctr.refunded_paise += payload.amount_paise
    ctr.reconciliation_status = _recon_status(ctr.amount_paise, ctr.reconciled_paise, ctr.refunded_paise)
    if ctr.refunded_paise >= ctr.amount_paise:
        ctr.status = "refunded"
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="contribution",
        entity_id=ctr.id,
        action="refunded",
        actor_id=user.id,
        reason=payload.reason,
        new_value={"refunded_paise": ctr.refunded_paise, "reconciliation_status": ctr.reconciliation_status},
    )
    db.commit()
    db.refresh(ctr)
    names = user_name_map(db, {ctr.contributor_id})
    return contribution_to_out(ctr, names)
