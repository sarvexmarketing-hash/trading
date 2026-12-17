"""Institutional Alerting & Notification Preference Service."""

from typing import Dict, List, Optional
import uuid

from sqlalchemy import desc, select, update
from sqlalchemy.orm import Session

from app.db.models import AlertNotification, NotificationPreference

ALERT_PREFERENCE_MAP: Dict[str, str] = {
    "NEW_PAPER_TRADE": "on_paper_trade",
    "ORDER_REJECTED": "on_order_rejection",
    "STOP_LOSS_HIT": "on_stop_loss_target",
    "TARGET_REACHED": "on_stop_loss_target",
    "DAILY_LOSS_LIMIT": "on_risk_breach",
    "PORTFOLIO_DRAWDOWN": "on_risk_breach",
    "RISK_LIMIT_VIOLATION": "on_risk_breach",
    "STALE_MARKET_DATA": "on_stale_data",
    "PROVIDER_OUTAGE": "on_provider_outage",
    "MODEL_DEGRADATION": "on_model_degradation",
}


def get_or_create_preferences(db: Session, user_id: uuid.UUID) -> NotificationPreference:
    pref = db.execute(
        select(NotificationPreference).where(NotificationPreference.user_id == user_id)
    ).scalar_one_or_none()
    if pref is None:
        pref = NotificationPreference(user_id=user_id)
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


def emit_alert(
    db: Session,
    alert_type: str,
    title: str,
    message: str,
    severity: str = "INFO",
    symbol: Optional[str] = None,
    user_id: Optional[uuid.UUID] = None,
    details: Optional[dict] = None,
    commit: bool = True,
) -> Optional[AlertNotification]:
    """Emit a structured alert respecting the user's notification preferences if user_id is present."""
    if user_id is not None:
        pref = get_or_create_preferences(db, user_id)
        pref_field = ALERT_PREFERENCE_MAP.get(alert_type)
        if pref_field and not getattr(pref, pref_field, True):
            return None

    alert = AlertNotification(
        user_id=user_id,
        alert_type=alert_type,
        severity=severity,
        symbol=symbol,
        title=title[:195],
        message=message[:595],
        details=details or {},
    )
    db.add(alert)
    if commit:
        db.commit()
        db.refresh(alert)
    return alert


def list_alerts(
    db: Session,
    user_id: Optional[uuid.UUID] = None,
    unread_only: bool = False,
    limit: int = 50,
) -> List[dict]:
    stmt = select(AlertNotification)
    if user_id is not None:
        stmt = stmt.where((AlertNotification.user_id == user_id) | (AlertNotification.user_id.is_(None)))
    if unread_only:
        stmt = stmt.where(AlertNotification.is_read.is_(False))
    rows = db.execute(stmt.order_by(desc(AlertNotification.created_at)).limit(limit)).scalars().all()
    return [
        {
            "id": str(a.id),
            "alert_type": a.alert_type,
            "severity": a.severity,
            "symbol": a.symbol,
            "title": a.title,
            "message": a.message,
            "is_read": a.is_read,
            "details": a.details,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


def mark_alerts_read(db: Session, user_id: uuid.UUID, alert_id: Optional[uuid.UUID] = None) -> int:
    stmt = update(AlertNotification).where(
        (AlertNotification.user_id == user_id) | (AlertNotification.user_id.is_(None))
    )
    if alert_id is not None:
        stmt = stmt.where(AlertNotification.id == alert_id)
    res = db.execute(stmt.values(is_read=True))
    db.commit()
    return int(res.rowcount or 0)
