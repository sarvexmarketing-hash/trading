"""Audit log helper for recording security, trading, and risk actions."""

from typing import Any, Dict, Optional
import uuid

from sqlalchemy.orm import Session

from app.db.models import AuditLog


def record_audit_event(
    db: Session,
    action: str,
    entity_type: str,
    entity_id: Optional[str] = None,
    user_id: Optional[uuid.UUID] = None,
    ip_address: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        ip_address=ip_address,
        details=details or {},
    )
    db.add(entry)
    db.flush()
    return entry
