from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.audit import record_audit
from app.db import get_db
from app.config import get_settings
from app.models import AuditLog, Contribution, Expense, Settlement, Trip, TripFund, TripMember, TripMemory, TripTicket, User, new_uuid
from app.storage import get_storage_client
from app.schemas import (
    AuditLogOut,
    DashboardOut,
    GroupReportOut,
    IndividualReportOut,
    TripCreateRequest,
    TripOut,
    TripStatusRequest,
    TripUpdateRequest,
)
from app.security import get_current_user, require_trip_member, require_trip_organizer
from app.services import (
    audit_logs_to_out,
    build_fund_overview,
    compute_fund_member_pools,
    compute_trip_balances,
    settlement_to_out,
    trip_to_out,
    user_name_map,
)

router = APIRouter(prefix="/trips", tags=["trips"])


@router.get("", response_model=list[TripOut])
def list_trips(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TripOut]:
    memberships = (
        db.query(TripMember)
        .filter(TripMember.user_id == user.id, TripMember.status == "active")
        .all()
    )
    role_by_trip = {m.trip_id: m.role for m in memberships}
    personal_budget_by_trip = {m.trip_id: m.personal_budget_paise for m in memberships}
    if not role_by_trip:
        return []
    trips = (
        db.query(Trip)
        .filter(Trip.id.in_(role_by_trip.keys()))
        .order_by(Trip.created_at.desc())
        .all()
    )
    return [
        trip_to_out(db, t, role=role_by_trip[t.id], my_personal_budget_paise=personal_budget_by_trip[t.id])
        for t in trips
    ]


@router.post("", response_model=TripOut, status_code=status.HTTP_201_CREATED)
def create_trip(
    payload: TripCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripOut:
    if payload.end_date < payload.start_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="End date cannot precede start date."
        )
    trip = Trip(
        id=payload.id or new_uuid(),
        name=payload.name.strip(),
        destination=payload.destination.strip(),
        description=payload.description,
        start_date=payload.start_date,
        end_date=payload.end_date,
        organizer_id=user.id,
        currency=payload.currency.upper(),
        budget_paise=payload.budget_paise,
        status="planning",
        version=1,
    )
    db.add(trip)
    db.flush()
    db.add(TripMember(trip_id=trip.id, user_id=user.id, role="organizer", status="active"))
    record_audit(
        db,
        trip_id=trip.id,
        entity_type="trip",
        entity_id=trip.id,
        action="created",
        actor_id=user.id,
        new_value={"name": trip.name, "destination": trip.destination, "status": trip.status},
    )
    db.commit()
    db.refresh(trip)
    return trip_to_out(db, trip, role="organizer")


@router.get("/{trip_id}", response_model=TripOut)
def get_trip(
    trip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripOut:
    membership = require_trip_member(db, trip_id, user.id)
    trip = db.get(Trip, trip_id)
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
    return trip_to_out(db, trip, role=membership.role)


@router.patch("/{trip_id}", response_model=TripOut)
def update_trip(
    trip_id: str,
    payload: TripUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripOut:
    require_trip_organizer(db, trip_id, user.id)
    trip = db.get(Trip, trip_id)
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
    prev = {"name": trip.name, "destination": trip.destination, "start_date": str(trip.start_date), "end_date": str(trip.end_date)}
    if payload.name is not None:
        trip.name = payload.name.strip()
    if payload.destination is not None:
        trip.destination = payload.destination.strip()
    if payload.description is not None:
        trip.description = payload.description
    if payload.start_date is not None:
        trip.start_date = payload.start_date
    if payload.end_date is not None:
        trip.end_date = payload.end_date
    if payload.currency is not None:
        trip.currency = payload.currency.upper()
    if payload.budget_paise is not None:
        trip.budget_paise = None if payload.budget_paise == 0 else payload.budget_paise
    if trip.end_date < trip.start_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="End date cannot precede start date."
        )
    trip.version += 1
    record_audit(
        db,
        trip_id=trip.id,
        entity_type="trip",
        entity_id=trip.id,
        action="updated",
        actor_id=user.id,
        previous_value=prev,
        new_value={"name": trip.name, "destination": trip.destination, "budget_paise": trip.budget_paise, "start_date": str(trip.start_date), "end_date": str(trip.end_date)},
    )
    db.commit()
    db.refresh(trip)
    me = db.query(TripMember).filter(TripMember.trip_id == trip_id, TripMember.user_id == user.id).first()
    return trip_to_out(db, trip, role="organizer", my_personal_budget_paise=me.personal_budget_paise if me else None)


@router.delete("/{trip_id}")
def delete_trip(
    trip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    require_trip_organizer(db, trip_id, user.id)
    trip = db.get(Trip, trip_id)
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
    settings = get_settings()
    if settings.storage_configured:
        mem_paths = [
            p for (p,) in db.query(TripMemory.object_path).filter(
                TripMemory.trip_id == trip_id, TripMemory.object_path.isnot(None)
            ).all()
        ]
        tkt_paths = [
            p for (p,) in db.query(TripTicket.object_path).filter(
                TripTicket.trip_id == trip_id, TripTicket.object_path.isnot(None)
            ).all()
        ]
        storage = get_storage_client()
        for path in mem_paths:
            storage.delete_object(settings.supabase_memories_bucket, path)
        for path in tkt_paths:
            storage.delete_object(settings.supabase_tickets_bucket, path)
    db.delete(trip)
    db.commit()
    return {"ok": True}


@router.post("/{trip_id}/status", response_model=TripOut)
def change_trip_status(
    trip_id: str,
    payload: TripStatusRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripOut:
    require_trip_organizer(db, trip_id, user.id)
    trip = db.get(Trip, trip_id)
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
    prev_status = trip.status
    action = "reopened" if prev_status == "completed" and payload.status in ("planning", "active") else "status_changed"
    trip.status = payload.status
    trip.version += 1
    record_audit(
        db,
        trip_id=trip.id,
        entity_type="trip",
        entity_id=trip.id,
        action=action,
        actor_id=user.id,
        reason=payload.reason,
        previous_value={"status": prev_status},
        new_value={"status": payload.status},
    )
    db.commit()
    db.refresh(trip)
    return trip_to_out(db, trip, role="organizer")


@router.get("/{trip_id}/dashboard", response_model=DashboardOut)
def get_dashboard(
    trip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardOut:
    membership = require_trip_member(db, trip_id, user.id)
    trip = db.get(Trip, trip_id)
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
    trip_out = trip_to_out(db, trip, role=membership.role, my_personal_budget_paise=membership.personal_budget_paise)
    expenses = (
        db.query(Expense)
        .filter(Expense.trip_id == trip_id, Expense.status == "posted", Expense.scope == "shared")
        .all()
    )
    total_actual = sum(-e.total_amount_paise if e.is_refund else e.total_amount_paise for e in expenses)
    contributions = (
        db.query(Contribution)
        .filter(Contribution.trip_id == trip_id, Contribution.status != "refunded")
        .all()
    )
    total_contributions = sum(c.amount_paise for c in contributions)
    bal_resp = compute_trip_balances(db, trip)
    pending_count = (
        db.query(Settlement)
        .filter(Settlement.trip_id == trip_id, Settlement.status == "recorded")
        .count()
    )
    logs = (
        db.query(AuditLog)
        .filter(
            AuditLog.trip_id == trip_id,
            (AuditLog.entity_type != "personal_expense") | (AuditLog.actor_id == user.id),
        )
        .order_by(AuditLog.created_at.desc())
        .limit(15)
        .all()
    )
    return DashboardOut(
        trip=trip_out,
        participant_count=trip_out.member_count,
        total_actual_expenses_paise=total_actual,
        budget_paise=trip.budget_paise,
        budget_remaining_paise=(trip.budget_paise - total_actual) if trip.budget_paise is not None else None,
        total_contributions_paise=total_contributions,
        balances=bal_resp.balances,
        suggested_settlements=bal_resp.suggested_settlements,
        pending_settlements_count=pending_count,
        recent_activity=audit_logs_to_out(db, logs),
    )


@router.get("/{trip_id}/reports/individual", response_model=IndividualReportOut)
def get_individual_report(
    trip_id: str,
    member_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IndividualReportOut:
    require_trip_member(db, trip_id, user.id)
    trip = db.get(Trip, trip_id)
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
    target_id = member_id or user.id
    bal_resp = compute_trip_balances(db, trip)
    bal = next((b for b in bal_resp.balances if b.user_id == target_id), None)
    if not bal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Participant not found in trip.")
    contributions = (
        db.query(Contribution)
        .filter(
            Contribution.trip_id == trip_id,
            Contribution.contributor_id == target_id,
            Contribution.status != "refunded",
        )
        .all()
    )
    contributions_total = sum(c.amount_paise for c in contributions)
    unreconciled_direct = sum(
        max(0, c.amount_paise - c.reconciled_paise - c.refunded_paise)
        for c in contributions
        if c.advance_type == "direct_provider"
    )
    personal_spending = 0
    personal_budget = None
    if target_id == user.id:
        p_exps = db.query(Expense).filter(
            Expense.trip_id == trip_id,
            Expense.status == "posted",
            Expense.scope == "personal",
            Expense.owner_id == user.id,
        ).all()
        personal_spending = sum(-e.total_amount_paise if e.is_refund else e.total_amount_paise for e in p_exps)
        me = db.query(TripMember).filter(TripMember.trip_id == trip_id, TripMember.user_id == user.id).first()
        personal_budget = me.personal_budget_paise if me else None

    _, applied_pool, unspent_pool = compute_fund_member_pools(db, trip_id)

    settlements = (
        db.query(Settlement)
        .filter(
            Settlement.trip_id == trip_id,
            (Settlement.from_user_id == target_id) | (Settlement.to_user_id == target_id),
        )
        .order_by(Settlement.created_at.desc())
        .all()
    )
    uids = {s.from_user_id for s in settlements} | {s.to_user_id for s in settlements}
    names = user_name_map(db, uids)
    return IndividualReportOut(
        trip_id=trip_id,
        user_id=target_id,
        full_name=bal.full_name,
        currency=trip.currency,
        total_paid_paise=bal.paid_paise,
        total_share_paise=bal.share_paise,
        personal_spending_paise=personal_spending,
        personal_budget_paise=personal_budget,
        personal_budget_remaining_paise=(personal_budget - personal_spending) if personal_budget is not None else None,
        shared_share_paise=bal.share_paise,
        applied_fund_contributions_paise=applied_pool.get(target_id, 0),
        unspent_fund_contributions_paise=unspent_pool.get(target_id, 0),
        unreconciled_direct_advances_paise=unreconciled_direct,
        total_contributions_paise=contributions_total,
        net_balance_paise=bal.net_balance_paise,
        outstanding_amount_paise=-bal.net_balance_paise if bal.net_balance_paise < 0 else 0,
        receivable_amount_paise=bal.net_balance_paise if bal.net_balance_paise > 0 else 0,
        settlement_history=[settlement_to_out(s, names) for s in settlements],
    )


@router.get("/{trip_id}/reports/group", response_model=GroupReportOut)
def get_group_report(
    trip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroupReportOut:
    require_trip_member(db, trip_id, user.id)
    trip = db.get(Trip, trip_id)
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
    # Group report includes SHARED posted expenses only.
    expenses = (
        db.query(Expense)
        .options(joinedload(Expense.shares))
        .filter(Expense.trip_id == trip_id, Expense.status == "posted", Expense.scope == "shared")
        .all()
    )
    cat_spend: dict[str, int] = defaultdict(int)
    member_shares: dict[str, int] = defaultdict(int)
    total_actual = 0
    for e in expenses:
        sign = -1 if e.is_refund else 1
        cat_spend[e.category] += sign * e.total_amount_paise
        total_actual += sign * e.total_amount_paise
        for s in e.shares:
            member_shares[s.user_id] += sign * s.share_paise

    contributions = (
        db.query(Contribution)
        .filter(Contribution.trip_id == trip_id, Contribution.status != "refunded")
        .all()
    )
    member_contrib: dict[str, int] = defaultdict(int)
    total_contrib = 0
    unreconciled_direct = 0
    for c in contributions:
        member_contrib[c.contributor_id] += c.amount_paise
        total_contrib += c.amount_paise
        if c.advance_type == "direct_provider":
            unreconciled_direct += max(0, c.amount_paise - c.reconciled_paise - c.refunded_paise)

    fund = db.query(TripFund).filter(TripFund.trip_id == trip_id).first()
    fund_overview = build_fund_overview(db, fund) if fund else None

    bal_resp = compute_trip_balances(db, trip)
    settlements = db.query(Settlement).filter(Settlement.trip_id == trip_id).all()
    return GroupReportOut(
        trip_id=trip_id,
        currency=trip.currency,
        total_actual_spending_paise=total_actual,
        budget_paise=trip.budget_paise,
        budget_remaining_paise=(trip.budget_paise - total_actual) if trip.budget_paise is not None else None,
        total_contributions_paise=total_contrib,
        common_fund_balance_paise=fund_overview.current_balance_paise if fund_overview else 0,
        common_fund_contributions_paise=fund_overview.total_contributions_paise if fund_overview else 0,
        common_fund_applied_paise=fund_overview.total_applied_to_expenses_paise if fund_overview else 0,
        unreconciled_direct_advances_paise=unreconciled_direct,
        category_spending_paise=dict(cat_spend),
        member_contributions_paise=dict(member_contrib),
        member_shares_paise=dict(member_shares),
        balances=bal_resp.balances,
        confirmed_settlements_paise=sum(s.amount_paise for s in settlements if s.status == "confirmed"),
        pending_settlements_paise=sum(s.amount_paise for s in settlements if s.status == "recorded"),
    )


@router.get("/{trip_id}/audit-logs", response_model=list[AuditLogOut])
def get_audit_logs(
    trip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AuditLogOut]:
    require_trip_member(db, trip_id, user.id)
    logs = (
        db.query(AuditLog)
        .filter(
            AuditLog.trip_id == trip_id,
            (AuditLog.entity_type != "personal_expense") | (AuditLog.actor_id == user.id),
        )
        .order_by(AuditLog.created_at.desc())
        .limit(100)
        .all()
    )
    return audit_logs_to_out(db, logs)
