import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session, joinedload

from app.audit import record_audit
from app.db import get_db
from app.models import Invitation, Trip, TripMember, User
from app.rate_limit import check_rate_limit, client_ip
from app.schemas import (
    InvitationAcceptRequest,
    InvitationCreateRequest,
    InvitationOut,
    PersonalBudgetRequest,
    TripMemberOut,
)
from app.security import get_current_user, require_trip_member, require_trip_organizer

router = APIRouter(tags=["members"])


@router.get("/trips/{trip_id}/members", response_model=list[TripMemberOut])
def list_members(
    trip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TripMemberOut]:
    require_trip_member(db, trip_id, user.id)
    rows = (
        db.query(TripMember)
        .options(joinedload(TripMember.user))
        .filter(TripMember.trip_id == trip_id)
        .order_by(TripMember.status.asc(), TripMember.joined_at.asc())
        .all()
    )
    return [
        TripMemberOut(
            id=m.id,
            trip_id=m.trip_id,
            user_id=m.user_id,
            full_name=m.user.full_name,
            email=m.user.email,
            role=m.role,
            personal_budget_paise=m.personal_budget_paise if m.user_id == user.id else None,
            status=m.status,
            joined_at=m.joined_at,
            removed_at=m.removed_at,
        )
        for m in rows
    ]


@router.patch("/trips/{trip_id}/members/me/budget", response_model=TripMemberOut)
def update_my_personal_budget(
    trip_id: str,
    payload: PersonalBudgetRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripMemberOut:
    membership = require_trip_member(db, trip_id, user.id)
    new_val = None if not payload.personal_budget_paise else payload.personal_budget_paise
    membership.personal_budget_paise = new_val
    db.commit()
    db.refresh(membership)
    return TripMemberOut(
        id=membership.id,
        trip_id=membership.trip_id,
        user_id=membership.user_id,
        full_name=user.full_name,
        email=user.email,
        role=membership.role,
        personal_budget_paise=membership.personal_budget_paise,
        status=membership.status,
        joined_at=membership.joined_at,
        removed_at=membership.removed_at,
    )


@router.post(
    "/trips/{trip_id}/invitations",
    response_model=InvitationOut,
    status_code=status.HTTP_201_CREATED,
)
def create_invitation(
    trip_id: str,
    payload: InvitationCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvitationOut:
    require_trip_organizer(db, trip_id, user.id)
    inv = Invitation(
        trip_id=trip_id,
        token=secrets.token_urlsafe(12),
        invited_by=user.id,
        email=payload.email.strip().lower() if payload.email else None,
        status="pending",
        expires_at=datetime.now(timezone.utc) + timedelta(hours=payload.expire_hours),
    )
    db.add(inv)
    db.flush()
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="invitation",
        entity_id=inv.id,
        action="created",
        actor_id=user.id,
        new_value={"email": inv.email, "expires_at": str(inv.expires_at)},
    )
    db.commit()
    db.refresh(inv)
    return InvitationOut.model_validate(inv)


@router.get("/trips/{trip_id}/invitations", response_model=list[InvitationOut])
def list_invitations(
    trip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[InvitationOut]:
    require_trip_organizer(db, trip_id, user.id)
    now = datetime.now(timezone.utc)
    invs = (
        db.query(Invitation)
        .filter(Invitation.trip_id == trip_id)
        .order_by(Invitation.created_at.desc())
        .all()
    )
    dirty = False
    for inv in invs:
        if inv.status == "pending" and inv.expires_at.replace(tzinfo=timezone.utc) < now:
            inv.status = "expired"
            dirty = True
    if dirty:
        db.commit()
    return [InvitationOut.model_validate(inv) for inv in invs]


@router.post("/trips/{trip_id}/invitations/{invitation_id}/revoke", response_model=InvitationOut)
def revoke_invitation(
    trip_id: str,
    invitation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvitationOut:
    require_trip_organizer(db, trip_id, user.id)
    inv = (
        db.query(Invitation)
        .filter(Invitation.id == invitation_id, Invitation.trip_id == trip_id)
        .first()
    )
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found.")
    if inv.status != "pending":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Cannot revoke {inv.status} invitation.")
    inv.status = "revoked"
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="invitation",
        entity_id=inv.id,
        action="revoked",
        actor_id=user.id,
    )
    db.commit()
    db.refresh(inv)
    return InvitationOut.model_validate(inv)


@router.post("/invitations/accept", response_model=TripMemberOut)
def accept_invitation(
    payload: InvitationAcceptRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripMemberOut:
    check_rate_limit(f"invite_accept:{client_ip(request)}:{user.id}", limit=10, window_seconds=60)
    inv = db.query(Invitation).filter(Invitation.token == payload.token.strip()).first()
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation token not found.")
    now = datetime.now(timezone.utc)
    if inv.status != "pending":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invitation is {inv.status}.")
    if inv.expires_at.replace(tzinfo=timezone.utc) < now:
        inv.status = "expired"
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invitation has expired.")
    if inv.email and inv.email.lower() != user.email.lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="This invitation is issued for a different email."
        )

    existing = (
        db.query(TripMember)
        .filter(TripMember.trip_id == inv.trip_id, TripMember.user_id == user.id)
        .first()
    )
    if existing and existing.status == "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You are already a member of this trip.")

    if existing:
        existing.status = "active"
        existing.removed_at = None
        member = existing
    else:
        member = TripMember(trip_id=inv.trip_id, user_id=user.id, role="member", status="active")
        db.add(member)

    inv.status = "accepted"
    inv.accepted_by = user.id
    db.flush()
    record_audit(
        db,
        trip_id=inv.trip_id,
        entity_type="member",
        entity_id=member.id,
        action="joined",
        actor_id=user.id,
        new_value={"user_id": user.id, "role": member.role},
    )
    db.commit()
    db.refresh(member)
    return TripMemberOut(
        id=member.id,
        trip_id=member.trip_id,
        user_id=member.user_id,
        full_name=user.full_name,
        email=user.email,
        role=member.role,
        status=member.status,
        joined_at=member.joined_at,
        removed_at=member.removed_at,
    )


@router.delete("/trips/{trip_id}/members/{member_user_id}")
def remove_member(
    trip_id: str,
    member_user_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    require_trip_organizer(db, trip_id, user.id)
    trip = db.get(Trip, trip_id)
    if trip and trip.organizer_id == member_user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Trip organizer cannot be removed."
        )
    member = (
        db.query(TripMember)
        .filter(TripMember.trip_id == trip_id, TripMember.user_id == member_user_id)
        .first()
    )
    if not member or member.status == "removed":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active member not found.")
    # Preserve financial history: soft-remove membership rather than deleting records.
    member.status = "removed"
    member.removed_at = datetime.now(timezone.utc)
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="member",
        entity_id=member.id,
        action="removed",
        actor_id=user.id,
        previous_value={"status": "active", "user_id": member_user_id},
        new_value={"status": "removed", "user_id": member_user_id},
    )
    db.commit()
    return {"ok": True, "member_user_id": member_user_id, "status": "removed"}
