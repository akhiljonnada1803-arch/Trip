from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.db import for_update, get_db
from app.models import Settlement, SettlementConfirmation, Trip, User, new_uuid
from app.schemas import (
    BalancesResponse,
    SettlementConfirmRequest,
    SettlementCreateRequest,
    SettlementOut,
)
from app.security import get_current_user, require_trip_member
from app.services import (
    assert_trip_participants,
    compute_trip_balances,
    settlement_to_out,
    user_name_map,
)

router = APIRouter(prefix="/trips/{trip_id}", tags=["settlements"])


@router.get("/balances", response_model=BalancesResponse)
def get_balances(
    trip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BalancesResponse:
    require_trip_member(db, trip_id, user.id)
    trip = db.get(Trip, trip_id)
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
    return compute_trip_balances(db, trip)


@router.get("/settlements", response_model=list[SettlementOut])
def list_settlements(
    trip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SettlementOut]:
    require_trip_member(db, trip_id, user.id)
    rows = (
        db.query(Settlement)
        .filter(Settlement.trip_id == trip_id)
        .order_by(Settlement.created_at.desc())
        .all()
    )
    uids = {r.from_user_id for r in rows} | {r.to_user_id for r in rows}
    names = user_name_map(db, uids)
    return [settlement_to_out(r, names) for r in rows]


@router.post("/settlements", response_model=SettlementOut, status_code=status.HTTP_201_CREATED)
def record_settlement(
    trip_id: str,
    payload: SettlementCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SettlementOut:
    require_trip_member(db, trip_id, user.id)
    if payload.from_user_id == payload.to_user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Payer and receiver must be different members."
        )
    if payload.idempotency_key:
        existing = (
            db.query(Settlement)
            .filter(Settlement.idempotency_key == payload.idempotency_key)
            .first()
        )
        if existing:
            names = user_name_map(db, {existing.from_user_id, existing.to_user_id})
            return settlement_to_out(existing, names)

    assert_trip_participants(db, trip_id, {payload.from_user_id, payload.to_user_id}, active_only=False)
    st = Settlement(
        id=payload.id or new_uuid(),
        trip_id=trip_id,
        from_user_id=payload.from_user_id,
        to_user_id=payload.to_user_id,
        amount_paise=payload.amount_paise,
        payment_reference=payload.payment_reference,
        note=payload.note,
        status="recorded",  # awaiting receiver confirmation
        idempotency_key=payload.idempotency_key,
        recorded_by=user.id,
    )
    db.add(st)
    db.flush()
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="settlement",
        entity_id=st.id,
        action="recorded",
        actor_id=user.id,
        new_value={
            "from_user_id": st.from_user_id,
            "to_user_id": st.to_user_id,
            "amount_paise": st.amount_paise,
            "status": st.status,
            "payment_reference": st.payment_reference,
        },
    )
    db.commit()
    db.refresh(st)
    names = user_name_map(db, {st.from_user_id, st.to_user_id})
    return settlement_to_out(st, names)


@router.post("/settlements/{settlement_id}/confirm", response_model=SettlementOut)
def confirm_settlement(
    trip_id: str,
    settlement_id: str,
    payload: SettlementConfirmRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SettlementOut:
    require_trip_member(db, trip_id, user.id)
    st = (
        for_update(
            db,
            db.query(Settlement).filter(Settlement.id == settlement_id, Settlement.trip_id == trip_id),
        ).first()
    )
    if not st:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Settlement not found.")
    if st.status != "recorded":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Settlement is already {st.status}.",
        )
    # PRD rule: the receiver must confirm a repayment before it is marked completed.
    if st.to_user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the receiving participant can confirm or reject this repayment.",
        )
    prev_status = st.status
    st.status = payload.decision
    db.add(
        SettlementConfirmation(
            settlement_id=st.id,
            confirmed_by=user.id,
            decision=payload.decision,
            note=payload.note,
        )
    )
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="settlement",
        entity_id=st.id,
        action=payload.decision,
        actor_id=user.id,
        reason=payload.note,
        previous_value={"status": prev_status},
        new_value={"status": st.status},
    )
    db.commit()
    db.refresh(st)
    names = user_name_map(db, {st.from_user_id, st.to_user_id})
    return settlement_to_out(st, names)
