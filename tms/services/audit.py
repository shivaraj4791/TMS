"""Append-only audit trail. Never pass passwords, hashes or image data."""

import json

from ..extensions import db
from ..models import AuditEvent


def record(user_id: int | None, action: str, entity: str | None = None,
           entity_id: int | None = None, details: dict | None = None) -> AuditEvent:
    event = AuditEvent(
        user_id=user_id, action=action, entity=entity, entity_id=entity_id,
        details_json=json.dumps(details, ensure_ascii=False, default=str) if details else None,
    )
    db.session.add(event)
    return event
