from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.db import for_update, get_db
from app.models import Contribution, FundTransaction, Trip, TripFund, User, new_uuid
from app.schemas import (
    FundContributionRequest,
    FundProviderPaymentRequest,
    FundRefundRequest,
    FundTransactionOut,
    TripFundCreateRequest,
    TripFundOverviewOut,
)
from app.security import get_current_user, require_trip_member, require_trip_organizer
from app.services import (
    _recon_status,
    assert_trip_participants,
    build_fund_overview,
    fund_tx_to_out,
    user_name_map,
)

router = APIRouter(prefix="/trips/{trip_id}/fund", tags=["funds"])


def _get_or_404_fund(db: Session, trip_id: str, *, lock: bool = False) -> TripFund:
    q = db.query(TripFund).filter(TripFund.trip_id == trip_id)
    fund = (for_update(db, q) if lock else q).first()
    if not fund:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Common trip fund has not been created yet.",
        )
    return fund


def _current_fund_balance(db: Session, fund_id: str) -> int:
    txs = db.query(FundTransaction).filter(FundTransaction.fund_id == fund_id).all()
    return sum(
        -t.amount_paise if t.tx_type == "provider_payment" else t.amount_paise
        for t in txs
    )


@router.post("", response_model=TripFundOverviewOut, status_code=status.HTTP_201_CREATED)
def create_trip_fund(
    trip_id: str,
    payload: TripFundCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripFundOverviewOut:
    require_trip_organizer(db, trip_id, user.id)
    existing = db.query(TripFund).filter(TripFund.trip_id == trip_id).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Common trip fund already exists.")
    trip = db.get(Trip, trip_id)
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
    fund = TripFund(
        trip_id=trip_id,
        name=payload.name.strip(),
        currency=(payload.currency or trip.currency).upper(),
        manager_id=user.id,
        status="active",
    )
    db.add(fund)
    db.flush()
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="trip_fund",
        entity_id=fund.id,
        action="created",
        actor_id=user.id,
        new_value={"name": fund.name, "currency": fund.currency},
    )
    db.commit()
    db.refresh(fund)
    return build_fund_overview(db, fund)


@router.get("", response_model=TripFundOverviewOut)
def get_trip_fund(
    trip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripFundOverviewOut:
    require_trip_member(db, trip_id, user.id)
    fund = _get_or_404_fund(db, trip_id)
    return build_fund_overview(db, fund)


@router.post("/contributions", response_model=FundTransactionOut, status_code=status.HTTP_201_CREATED)
def add_fund_contribution(
    trip_id: str,
    payload: FundContributionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FundTransactionOut:
    membership = require_trip_member(db, trip_id, user.id)
    if payload.member_id != user.id and membership.role != "organizer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the organizer can record a common fund contribution on behalf of another member.",
        )
    fund = _get_or_404_fund(db, trip_id)
    if payload.idempotency_key:
        existing = db.query(FundTransaction).filter(
            FundTransaction.idempotency_key == payload.idempotency_key
        ).first()
        if existing:
            return fund_tx_to_out(existing, user_name_map(db, {existing.member_id} if existing.member_id else set()))

    assert_trip_participants(db, trip_id, {payload.member_id}, active_only=True)
    tx = FundTransaction(
        id=payload.id or new_uuid(),
        fund_id=fund.id,
        trip_id=trip_id,
        tx_type="contribution",
        member_id=payload.member_id,
        amount_paise=payload.amount_paise,
        reconciliation_status="not_applicable",
        tx_date=payload.tx_date,
        payment_reference=payload.payment_reference,
        note=payload.note,
        idempotency_key=payload.idempotency_key,
        created_by=user.id,
    )
    db.add(tx)
    db.flush()
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="fund_transaction",
        entity_id=tx.id,
        action="contribution_recorded",
        actor_id=user.id,
        new_value={"member_id": tx.member_id, "amount_paise": tx.amount_paise},
    )
    db.commit()
    db.refresh(tx)
    return fund_tx_to_out(tx, user_name_map(db, {tx.member_id} if tx.member_id else set()))


@router.post("/provider-payments", response_model=FundTransactionOut, status_code=status.HTTP_201_CREATED)
def record_provider_payment(
    trip_id: str,
    payload: FundProviderPaymentRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FundTransactionOut:
    require_trip_organizer(db, trip_id, user.id)
    fund = _get_or_404_fund(db, trip_id, lock=True)
    if payload.idempotency_key:
        existing = db.query(FundTransaction).filter(
            FundTransaction.idempotency_key == payload.idempotency_key
        ).first()
        if existing:
            return fund_tx_to_out(existing, {})

    available_cash = _current_fund_balance(db, fund.id)
    if payload.amount_paise > available_cash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Insufficient common fund balance ({available_cash} paise available).",
        )
    tx = FundTransaction(
        id=payload.id or new_uuid(),
        fund_id=fund.id,
        trip_id=trip_id,
        tx_type="provider_payment",
        provider_name=payload.provider_name.strip(),
        amount_paise=payload.amount_paise,
        reconciled_paise=0,
        refunded_paise=0,
        reconciliation_status="unreconciled",
        tx_date=payload.tx_date,
        payment_reference=payload.payment_reference,
        note=payload.note,
        idempotency_key=payload.idempotency_key,
        created_by=user.id,
    )
    db.add(tx)
    db.flush()
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="fund_transaction",
        entity_id=tx.id,
        action="provider_payment_recorded",
        actor_id=user.id,
        new_value={"provider_name": tx.provider_name, "amount_paise": tx.amount_paise},
    )
    db.commit()
    db.refresh(tx)
    return fund_tx_to_out(tx, {})


@router.post("/refunds", response_model=FundTransactionOut, status_code=status.HTTP_201_CREATED)
def record_fund_refund(
    trip_id: str,
    payload: FundRefundRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FundTransactionOut:
    require_trip_organizer(db, trip_id, user.id)
    fund = _get_or_404_fund(db, trip_id, lock=True)
    if payload.idempotency_key:
        existing = db.query(FundTransaction).filter(
            FundTransaction.idempotency_key == payload.idempotency_key
        ).first()
        if existing:
            return fund_tx_to_out(existing, {})

    related = None
    if payload.related_tx_id:
        related = for_update(
            db,
            db.query(FundTransaction).filter(
                FundTransaction.id == payload.related_tx_id,
                FundTransaction.fund_id == fund.id,
                FundTransaction.tx_type == "provider_payment",
            ),
        ).first()
        if not related:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Referenced provider payment not found.",
            )
        refundable = related.amount_paise - related.reconciled_paise - related.refunded_paise
        if payload.amount_paise > refundable:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Refund exceeds unreconciled provider payment balance ({refundable} paise).",
            )
        related.refunded_paise += payload.amount_paise
        related.reconciliation_status = _recon_status(
            related.amount_paise, related.reconciled_paise, related.refunded_paise
        )

    tx = FundTransaction(
        id=payload.id or new_uuid(),
        fund_id=fund.id,
        trip_id=trip_id,
        tx_type="refund",
        provider_name=payload.provider_name or (related.provider_name if related else None),
        related_tx_id=payload.related_tx_id,
        amount_paise=payload.amount_paise,
        reconciliation_status="not_applicable",
        tx_date=payload.tx_date,
        payment_reference=payload.payment_reference,
        note=payload.note,
        idempotency_key=payload.idempotency_key,
        created_by=user.id,
    )
    db.add(tx)
    db.flush()
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="fund_transaction",
        entity_id=tx.id,
        action="refund_recorded",
        actor_id=user.id,
        new_value={"related_tx_id": tx.related_tx_id, "amount_paise": tx.amount_paise},
    )
    db.commit()
    db.refresh(tx)
    return fund_tx_to_out(tx, {})
