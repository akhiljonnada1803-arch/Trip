from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.db import get_db
from app.models import TripStop, User, new_uuid, utc_now
from app.schemas import TripStopCreateRequest, TripStopOut, TripStopUpdateRequest
from app.security import get_current_user, require_trip_member

router = APIRouter(prefix="/trips/{trip_id}/stops", tags=["stops"])


class MoveStopRequest(BaseModel):
    direction: str  # "up" | "down"


def _stop_to_out(s: TripStop) -> TripStopOut:
    return TripStopOut(
        id=s.id,
        trip_id=s.trip_id,
        added_by=s.added_by,
        title=s.title,
        stop_order=s.stop_order,
        is_covered=s.is_covered,
        covered_at=s.covered_at,
        scheduled_time=s.scheduled_time,
        created_at=s.created_at,
    )


@router.get("", response_model=list[TripStopOut])
def list_stops(
    trip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TripStopOut]:
    require_trip_member(db, trip_id, user.id)
    rows = (
        db.query(TripStop)
        .filter(TripStop.trip_id == trip_id)
        .order_by(TripStop.stop_order.asc(), TripStop.created_at.asc())
        .all()
    )
    return [_stop_to_out(r) for r in rows]


@router.post("", response_model=TripStopOut, status_code=status.HTTP_201_CREATED)
def create_stop(
    trip_id: str,
    payload: TripStopCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripStopOut:
    require_trip_member(db, trip_id, user.id)
    max_order = db.query(func.coalesce(func.max(TripStop.stop_order), -1)).filter(TripStop.trip_id == trip_id).scalar()
    stop = TripStop(
        id=new_uuid(),
        trip_id=trip_id,
        added_by=user.id,
        title=payload.title.strip(),
        stop_order=int(max_order) + 1,
        is_covered=False,
        scheduled_time=payload.scheduled_time.strip() if payload.scheduled_time else None,
    )
    db.add(stop)
    db.flush()
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="trip_stop",
        entity_id=stop.id,
        action="created",
        actor_id=user.id,
        new_value={"title": stop.title},
    )
    db.commit()
    db.refresh(stop)
    return _stop_to_out(stop)


@router.patch("/{stop_id}", response_model=TripStopOut)
def update_stop(
    trip_id: str,
    stop_id: str,
    payload: TripStopUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripStopOut:
    require_trip_member(db, trip_id, user.id)
    stop = db.query(TripStop).filter(TripStop.id == stop_id, TripStop.trip_id == trip_id).first()
    if not stop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stop not found.")
    if payload.title is not None:
        stop.title = payload.title.strip()
    if payload.scheduled_time is not None:
        stop.scheduled_time = payload.scheduled_time.strip() or None
    if payload.is_covered is not None and payload.is_covered != stop.is_covered:
        stop.is_covered = payload.is_covered
        stop.covered_at = utc_now() if payload.is_covered else None
    db.commit()
    db.refresh(stop)
    return _stop_to_out(stop)


@router.delete("/{stop_id}")
def delete_stop(
    trip_id: str,
    stop_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    membership = require_trip_member(db, trip_id, user.id)
    stop = db.query(TripStop).filter(TripStop.id == stop_id, TripStop.trip_id == trip_id).first()
    if not stop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stop not found.")
    if stop.added_by != user.id and membership.role != "organizer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Only the author or organizer can delete this stop."
        )
    db.delete(stop)
    db.commit()
    return {"ok": True}


@router.post("/{stop_id}/move", response_model=list[TripStopOut])
def move_stop(
    trip_id: str,
    stop_id: str,
    payload: MoveStopRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TripStopOut]:
    require_trip_member(db, trip_id, user.id)
    if payload.direction not in ("up", "down"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Direction must be 'up' or 'down'.")
    rows = (
        db.query(TripStop)
        .filter(TripStop.trip_id == trip_id)
        .order_by(TripStop.stop_order.asc(), TripStop.created_at.asc())
        .all()
    )
    idx = next((i for i, r in enumerate(rows) if r.id == stop_id), None)
    if idx is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stop not found.")
    swap_idx = idx - 1 if payload.direction == "up" else idx + 1
    if 0 <= swap_idx < len(rows):
        rows[idx], rows[swap_idx] = rows[swap_idx], rows[idx]
        for order, row in enumerate(rows):
            row.stop_order = order
        db.commit()
    return [_stop_to_out(r) for r in rows]
