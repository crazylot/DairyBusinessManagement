"""Audit log helper. Call inside the same DB transaction as the change."""
from decimal import Decimal

from sqlalchemy.orm import Session

from .models import AuditLog


def _jsonable(v):
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return v


def audit(db: Session, user_id: int | None, action: str, entity: str, entity_id: int | None, **details) -> None:
    db.add(AuditLog(user_id=user_id, action=action, entity=entity, entity_id=entity_id, details=_jsonable(details) or None))
