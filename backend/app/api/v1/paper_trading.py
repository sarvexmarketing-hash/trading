"""Portfolio & Simulated Paper Trading Endpoints."""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models import PaperExecution, PaperOrder, PortfolioSnapshot, Stock, Transaction, User
from app.db.session import get_db
from app.paper_trading.engine import (
    cancel_paper_order,
    compute_portfolio_summary,
    get_or_create_portfolio,
    place_paper_order,
    sweep_open_orders,
)
from app.paper_trading.strategies import get_strategy_leaderboard

router = APIRouter(tags=["Portfolio & Paper Trading"])


class PlacePaperOrderRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    side: Literal["BUY", "SELL"]
    quantity: int = Field(gt=0, le=1_000_000)
    order_type: Literal["MARKET", "LIMIT", "STOP_LOSS", "TARGET"] = "MARKET"
    limit_price: Optional[float] = Field(default=None, gt=0)
    trigger_price: Optional[float] = Field(default=None, gt=0)
    stop_loss: Optional[float] = Field(default=None, gt=0)
    target_price: Optional[float] = Field(default=None, gt=0)
    strategy_tag: Optional[str] = Field(default="manual", max_length=64)
    enforce_session: Optional[bool] = None
    available_volume: Optional[int] = Field(default=None, ge=0)


@router.get("/portfolio")
def get_portfolio(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pf = get_or_create_portfolio(db, user.id)
    return compute_portfolio_summary(db, pf)


@router.post("/paper-trading/orders")
def create_paper_order(
    payload: PlacePaperOrderRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return place_paper_order(
            db=db,
            user_id=user.id,
            symbol=payload.symbol,
            side=payload.side,
            quantity=payload.quantity,
            order_type=payload.order_type,
            limit_price=payload.limit_price,
            stop_loss=payload.stop_loss,
            target_price=payload.target_price,
            trigger_price=payload.trigger_price,
            strategy_tag=payload.strategy_tag,
            ip_address=request.client.host if request.client else None,
            enforce_session=payload.enforce_session,
            available_volume=payload.available_volume,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/paper-trading/orders/{order_id}/cancel")
def cancel_order(
    order_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return cancel_paper_order(
            db=db,
            user_id=user.id,
            order_id=order_id,
            ip_address=request.client.host if request.client else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/paper-trading/sweep")
def trigger_order_sweep(
    allow_after_hours: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return sweep_open_orders(db=db, user_id=user.id, allow_after_hours=allow_after_hours)


@router.get("/paper-trading/orders")
def list_paper_orders(
    limit: int = 50,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pf = get_or_create_portfolio(db, user.id)
    rows = db.execute(
        select(PaperOrder, Stock)
        .join(Stock, PaperOrder.stock_id == Stock.id)
        .where(PaperOrder.portfolio_id == pf.id)
        .order_by(desc(PaperOrder.created_at))
        .limit(limit)
    ).all()
    return {
        "is_paper": True,
        "orders": [
            {
                "order_id": str(o.id),
                "symbol": s.symbol,
                "side": o.side,
                "order_type": o.order_type,
                "quantity": o.quantity,
                "filled_quantity": o.filled_quantity,
                "remaining_quantity": o.remaining_quantity,
                "limit_price": o.limit_price,
                "filled_price": o.filled_price,
                "slippage_bps": o.slippage_bps,
                "charges": o.charges,
                "stop_loss": o.stop_loss,
                "target_price": o.target_price,
                "status": o.status,
                "rejection_reason": o.rejection_reason,
                "session_checked": o.session_checked,
                "strategy_tag": o.strategy_tag,
                "data_freshness": o.data_freshness,
                "created_at": o.created_at.isoformat(),
                "filled_at": o.filled_at.isoformat() if o.filled_at else None,
                "cancelled_at": o.cancelled_at.isoformat() if o.cancelled_at else None,
            }
            for o, s in rows
        ],
    }


@router.get("/paper-trading/executions")
def list_executions(
    limit: int = 50,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pf = get_or_create_portfolio(db, user.id)
    rows = db.execute(
        select(PaperExecution, Stock)
        .join(Stock, PaperExecution.stock_id == Stock.id)
        .where(PaperExecution.portfolio_id == pf.id)
        .order_by(desc(PaperExecution.executed_at))
        .limit(limit)
    ).all()
    return {
        "is_paper": True,
        "executions": [
            {
                "execution_id": str(e.id),
                "order_id": str(e.order_id),
                "symbol": s.symbol,
                "side": e.side,
                "fill_quantity": e.fill_quantity,
                "reference_price": e.reference_price,
                "fill_price": e.fill_price,
                "spread_bps": e.spread_bps,
                "impact_bps": e.impact_bps,
                "slippage_bps": e.slippage_bps,
                "brokerage_inr": e.brokerage_inr,
                "statutory_charges_inr": e.statutory_charges_inr,
                "total_charges_inr": e.total_charges_inr,
                "realized_pnl_inr": e.realized_pnl_inr,
                "is_partial": e.is_partial,
                "executed_at": e.executed_at.isoformat(),
            }
            for e, s in rows
        ],
    }


@router.get("/paper-trading/equity-curve")
def get_equity_curve(
    limit: int = 120,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pf = get_or_create_portfolio(db, user.id)
    rows = db.execute(
        select(PortfolioSnapshot)
        .where(PortfolioSnapshot.portfolio_id == pf.id)
        .order_by(asc(PortfolioSnapshot.timestamp))
        .limit(limit)
    ).scalars().all()
    return {
        "is_paper": True,
        "snapshots": [
            {
                "timestamp": r.timestamp.isoformat(),
                "total_equity": round(r.total_equity, 2),
                "cash_balance": round(r.cash_balance, 2),
                "invested_value": round(r.invested_value, 2),
                "realized_pnl": round(r.realized_pnl, 2),
                "unrealized_pnl": round(r.unrealized_pnl, 2),
                "daily_pnl": round(r.daily_pnl, 2),
                "drawdown_pct": round(r.drawdown_pct, 2),
                "exposure_pct": round(r.exposure_pct, 2),
            }
            for r in rows
        ],
    }


@router.get("/paper-trading/strategies")
def list_strategy_leaderboard(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pf = get_or_create_portfolio(db, user.id)
    return get_strategy_leaderboard(db, portfolio_id=pf.id)


@router.get("/paper-trading/transactions")
def list_transactions(
    limit: int = 50,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pf = get_or_create_portfolio(db, user.id)
    rows = db.execute(
        select(Transaction, Stock)
        .outerjoin(Stock, Transaction.stock_id == Stock.id)
        .where(Transaction.portfolio_id == pf.id)
        .order_by(desc(Transaction.created_at))
        .limit(limit)
    ).all()
    return {
        "is_paper": True,
        "transactions": [
            {
                "id": str(t.id),
                "symbol": s.symbol if s else None,
                "txn_type": t.txn_type,
                "quantity": t.quantity,
                "price": t.price,
                "gross_amount": float(t.gross_amount),
                "charges": float(t.charges),
                "net_amount": float(t.net_amount),
                "realized_pnl": float(t.realized_pnl),
                "created_at": t.created_at.isoformat(),
            }
            for t, s in rows
        ],
    }
