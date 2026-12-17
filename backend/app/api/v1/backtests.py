"""Historical Strategy Backtesting Endpoints."""

from datetime import datetime
from typing import Literal
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.v1.helpers import load_candles_df, resolve_stock
from app.backtesting.engine import BacktestConfig, run_backtest
from app.db.models import BacktestRun, BacktestTrade, Stock, User
from app.db.session import get_db

router = APIRouter(prefix="/backtests", tags=["Backtesting"])


class RunBacktestRequest(BaseModel):
    symbol: str = Field(default="RELIANCE", min_length=1, max_length=32)
    exchange: str = Field(default="NSE", min_length=2, max_length=16)
    strategy_name: Literal["technical", "xgboost", "lstm", "ensemble"] = "ensemble"
    timeframe: str = "1d"
    initial_capital: float = Field(default=1_000_000.0, ge=10_000.0, le=100_000_000.0)
    position_size_pct: float = Field(default=0.25, ge=0.05, le=0.95)
    atr_stop_mult: float = Field(default=2.0, ge=0.5, le=5.0)
    atr_target_mult: float = Field(default=3.2, ge=1.0, le=8.0)
    slippage_bps: float = Field(default=5.0, ge=0.0, le=50.0)


@router.get("")
def list_backtests(limit: int = 20, db: Session = Depends(get_db)):
    rows = db.execute(
        select(BacktestRun, Stock)
        .join(Stock, BacktestRun.stock_id == Stock.id)
        .order_by(desc(BacktestRun.created_at))
        .limit(limit)
    ).all()

    return {
        "count": len(rows),
        "runs": [
            {
                "id": str(r.id),
                "symbol": s.symbol,
                "strategy_name": r.strategy_name,
                "timeframe": r.timeframe,
                "start_date": r.start_date.isoformat(),
                "end_date": r.end_date.isoformat(),
                "initial_capital": r.initial_capital,
                "final_capital": r.final_capital,
                "total_return_pct": r.total_return_pct,
                "cagr_pct": r.cagr_pct,
                "win_rate_pct": r.win_rate_pct,
                "profit_factor": r.profit_factor,
                "max_drawdown_pct": r.max_drawdown_pct,
                "sharpe_ratio": r.sharpe_ratio,
                "sortino_ratio": r.sortino_ratio,
                "avg_win_pct": r.avg_win_pct,
                "avg_loss_pct": r.avg_loss_pct,
                "num_trades": r.num_trades,
                "avg_holding_bars": r.avg_holding_bars,
                "total_costs_inr": r.total_costs_inr,
                "equity_curve": r.equity_curve,
                "created_at": r.created_at.isoformat(),
            }
            for r, s in rows
        ],
    }


@router.get("/{run_id}")
def get_backtest_detail(run_id: str, db: Session = Depends(get_db)):
    try:
        uid = uuid.UUID(run_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid backtest ID") from exc

    run = db.get(BacktestRun, uid)
    if run is None:
        raise HTTPException(status_code=404, detail="Backtest run not found")
    stock = db.get(Stock, run.stock_id)
    trades = db.execute(select(BacktestTrade).where(BacktestTrade.backtest_run_id == run.id)).scalars().all()
    return {
        "id": str(run.id),
        "symbol": stock.symbol if stock else "",
        "strategy_name": run.strategy_name,
        "timeframe": run.timeframe,
        "initial_capital": run.initial_capital,
        "final_capital": run.final_capital,
        "total_return_pct": run.total_return_pct,
        "cagr_pct": run.cagr_pct,
        "win_rate_pct": run.win_rate_pct,
        "profit_factor": run.profit_factor,
        "max_drawdown_pct": run.max_drawdown_pct,
        "sharpe_ratio": run.sharpe_ratio,
        "sortino_ratio": run.sortino_ratio,
        "num_trades": run.num_trades,
        "total_costs_inr": run.total_costs_inr,
        "equity_curve": run.equity_curve,
        "trades": [
            {
                "id": str(t.id),
                "side": t.side,
                "entry_time": t.entry_time.isoformat(),
                "exit_time": t.exit_time.isoformat(),
                "entry_price": t.entry_price,
                "exit_price": t.exit_price,
                "quantity": t.quantity,
                "gross_pnl": t.gross_pnl,
                "transaction_cost": t.transaction_cost,
                "slippage_cost": t.slippage_cost,
                "net_pnl": t.net_pnl,
                "return_pct": t.return_pct,
                "exit_reason": t.exit_reason,
                "holding_bars": t.holding_bars,
            }
            for t in trades
        ],
    }


@router.post("/run")
def execute_backtest(
    payload: RunBacktestRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stk, exch = resolve_stock(db, payload.symbol, payload.exchange)
    df, freshness = load_candles_df(db, stk, exch.code, timeframe=payload.timeframe, limit=600)
    if len(df) < 130:
        raise HTTPException(status_code=400, detail="Insufficient candle history for walk-forward backtest.")

    cfg = BacktestConfig(
        strategy_name=payload.strategy_name,
        initial_capital=payload.initial_capital,
        position_size_pct=payload.position_size_pct,
        atr_stop_mult=payload.atr_stop_mult,
        atr_target_mult=payload.atr_target_mult,
        slippage_bps=payload.slippage_bps,
    )
    res = run_backtest(df, cfg)

    run = BacktestRun(
        user_id=user.id,
        stock_id=stk.id,
        strategy_name=payload.strategy_name,
        timeframe=payload.timeframe,
        start_date=datetime.fromisoformat(res["start_date"]),
        end_date=datetime.fromisoformat(res["end_date"]),
        initial_capital=res["initial_capital"],
        final_capital=res["final_capital"],
        total_return_pct=res["total_return_pct"],
        cagr_pct=res["cagr_pct"],
        win_rate_pct=res["win_rate_pct"],
        profit_factor=res["profit_factor"],
        max_drawdown_pct=res["max_drawdown_pct"],
        sharpe_ratio=res["sharpe_ratio"],
        sortino_ratio=res["sortino_ratio"],
        avg_win_pct=res["avg_win_pct"],
        avg_loss_pct=res["avg_loss_pct"],
        num_trades=res["num_trades"],
        avg_holding_bars=res["avg_holding_bars"],
        total_costs_inr=res["total_costs_inr"],
        config=payload.model_dump(),
        equity_curve=res["equity_curve"],
    )
    db.add(run)
    db.flush()

    for tr in res["trades"]:
        db.add(
            BacktestTrade(
                backtest_run_id=run.id,
                side=tr["side"],
                entry_time=datetime.fromisoformat(tr["entry_time"]),
                exit_time=datetime.fromisoformat(tr["exit_time"]),
                entry_price=tr["entry_price"],
                exit_price=tr["exit_price"],
                quantity=tr["quantity"],
                gross_pnl=tr["gross_pnl"],
                transaction_cost=tr["transaction_cost"],
                slippage_cost=tr["slippage_cost"],
                net_pnl=tr["net_pnl"],
                return_pct=tr["return_pct"],
                exit_reason=tr["exit_reason"],
                holding_bars=tr["holding_bars"],
            )
        )
    db.commit()

    return {
        "run_id": str(run.id),
        "symbol": stk.symbol,
        "data_freshness": freshness.value,
        **res,
    }
