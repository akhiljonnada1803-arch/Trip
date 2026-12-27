import json
from typing import Any
from sqlalchemy.orm import Session

from app.models import AuditLog


def record_audit(
    db: Session,
    *,
    trip_id: str,
    entity_type: str,
    entity_id: str,
    action: str,
    actor_id: str,
    reason: str | None = None,
    previous_value: dict[str, Any] | None = None,
    new_value: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        trip_id=trip_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        actor_id=actor_id,
        reason=reason,
        previous_value=json.dumps(previous_value, default=str) if previous_value is not None else None,
        new_value=json.dumps(new_value, default=str) if new_value is not None else None,
    )
    db.add(entry)
    return entry
