"""Risk Analytics & User Risk Settings Endpoints."""

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.audit import record_audit_event
from app.db.models import RiskEvent, RiskSetting, User
from app.db.session import get_db
from app.paper_trading.engine import compute_portfolio_summary, get_or_create_portfolio, get_user_risk_policy
from sqlalchemy import desc

router = APIRouter(tags=["Risk Management"])


class RiskSettingsUpdate(BaseModel):
    max_risk_per_trade_pct: float = Field(ge=0.2, le=5.0)
    max_position_pct: float = Field(ge=2.0, le=50.0)
    max_total_exposure_pct: float = Field(ge=10.0, le=100.0)
    max_daily_loss_pct: float = Field(ge=0.5, le=15.0)
    max_drawdown_pct: float = Field(ge=2.0, le=40.0)
    min_risk_reward: float = Field(ge=1.0, le=5.0)
    max_sector_concentration_pct: float = Field(ge=10.0, le=80.0)
    atr_stop_multiplier: float = Field(ge=0.5, le=5.0)
    max_consecutive_losses: int = Field(default=3, ge=1, le=20)
    max_correlated_positions: int = Field(default=3, ge=1, le=15)
    disable_low_vol_signals: bool = True
    disable_midcap_signals: bool = True
    circuit_breaker_active: bool = False
    allow_stale_data_signals: bool = False


@router.get("/risk/analytics")
def get_risk_analytics(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pf = get_or_create_portfolio(db, user.id)
    summary = compute_portfolio_summary(db, pf)
    policy = get_user_risk_policy(db, user.id)

    total_eq = float(summary["total_equity"])
    drawdown_pct = float(summary["drawdown_pct"])

    sector_breakdown = [
        {
            "sector": sec,
            "value_inr": val,
            "allocation_pct": round((val / total_eq) * 100.0, 2) if total_eq else 0.0,
            "limit_pct": policy.max_sector_concentration_pct,
        }
        for sec, val in summary["sector_exposures"].items()
    ]

    recent_events = db.execute(
        select(RiskEvent)
        .where((RiskEvent.user_id == user.id) | (RiskEvent.user_id.is_(None)))
        .order_by(desc(RiskEvent.created_at))
        .limit(20)
    ).scalars().all()

    return {
        "total_equity": total_eq,
        "cash_balance": summary["cash_balance"],
        "exposure_pct": summary["exposure_pct"],
        "max_total_exposure_pct": policy.max_total_exposure_pct,
        "current_drawdown_pct": drawdown_pct,
        "max_drawdown_pct": policy.max_drawdown_pct,
        "consecutive_losses": summary["consecutive_losses"],
        "max_consecutive_losses": policy.max_consecutive_losses,
        "circuit_breaker_active": policy.circuit_breaker_active,
        "sector_concentration": sector_breakdown,
        "positions": summary["positions"],
        "recent_risk_events": [
            {
                "id": str(ev.id),
                "symbol": ev.symbol,
                "event_type": ev.event_type,
                "severity": ev.severity,
                "reason": ev.reason,
                "details": ev.details,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in recent_events
        ],
        "policy": policy.__dict__,
    }


@router.get("/risk/events")
def list_risk_events(
    limit: int = 50,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(RiskEvent)
        .where((RiskEvent.user_id == user.id) | (RiskEvent.user_id.is_(None)))
        .order_by(desc(RiskEvent.created_at))
        .limit(limit)
    ).scalars().all()
    return {
        "events": [
            {
                "id": str(ev.id),
                "symbol": ev.symbol,
                "event_type": ev.event_type,
                "severity": ev.severity,
                "reason": ev.reason,
                "details": ev.details,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in rows
        ]
    }


@router.get("/settings/risk")
def get_risk_settings(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    policy = get_user_risk_policy(db, user.id)
    return policy.__dict__


@router.put("/settings/risk")
def update_risk_settings(
    payload: RiskSettingsUpdate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rs = db.execute(select(RiskSetting).where(RiskSetting.user_id == user.id)).scalar_one_or_none()
    if rs is None:
        rs = RiskSetting(user_id=user.id)
        db.add(rs)

    for field, val in payload.model_dump().items():
        setattr(rs, field, val)

    record_audit_event(
        db,
        action="RISK_SETTINGS_UPDATED",
        entity_type="RiskSetting",
        entity_id=str(user.id),
        user_id=user.id,
        ip_address=request.client.host if request.client else None,
        details=payload.model_dump(),
    )
    db.commit()
    return payload.model_dump()
