"""Alerting & Notification Preferences Endpoints."""

from typing import Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.alerts.service import get_or_create_preferences, list_alerts, mark_alerts_read
from app.api.deps import get_current_user
from app.core.audit import record_audit_event
from app.db.models import User
from app.db.session import get_db

router = APIRouter(prefix="/alerts", tags=["Alerts & Notifications"])


class NotificationPreferencesUpdate(BaseModel):
    on_paper_trade: bool = True
    on_order_rejection: bool = True
    on_stop_loss_target: bool = True
    on_risk_breach: bool = True
    on_stale_data: bool = True
    on_provider_outage: bool = True
    on_model_degradation: bool = True


@router.get("")
def get_alerts(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = list_alerts(db, user_id=user.id, unread_only=unread_only, limit=limit)
    unread_count = sum(1 for item in items if not item["is_read"])
    return {"alerts": items, "unread_count": unread_count}


@router.post("/read")
def ack_alerts(
    alert_id: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uid: Optional[uuid.UUID] = None
    if alert_id:
        try:
            uid = uuid.UUID(alert_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid alert_id UUID") from exc
    count = mark_alerts_read(db, user_id=user.id, alert_id=uid)
    return {"marked_read": count}


@router.get("/preferences")
def get_alert_preferences(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = get_or_create_preferences(db, user.id)
    return {
        "on_paper_trade": pref.on_paper_trade,
        "on_order_rejection": pref.on_order_rejection,
        "on_stop_loss_target": pref.on_stop_loss_target,
        "on_risk_breach": pref.on_risk_breach,
        "on_stale_data": pref.on_stale_data,
        "on_provider_outage": pref.on_provider_outage,
        "on_model_degradation": pref.on_model_degradation,
    }


@router.put("/preferences")
def update_alert_preferences(
    payload: NotificationPreferencesUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = get_or_create_preferences(db, user.id)
    for k, v in payload.model_dump().items():
        setattr(pref, k, v)
    record_audit_event(
        db,
        action="NOTIFICATION_PREFERENCES_UPDATED",
        entity_type="NotificationPreference",
        entity_id=str(user.id),
        user_id=user.id,
        details=payload.model_dump(),
    )
    db.commit()
    return payload.model_dump()
