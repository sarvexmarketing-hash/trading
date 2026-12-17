"""Strategy-Level Performance Monitoring & Leaderboard vs Passive/Naive Baselines."""

from datetime import datetime
import math
from typing import Dict, List, Optional

import numpy as np
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db.models import PaperExecution, PaperOrder, StrategyPerformance, TradingSignal
from app.market_data.calendar import UTC

MONITORED_STRATEGIES = (
    "dynamic_ensemble",
    "regime_aware",
    "sector_rotation",
    "volatility_aware",
    "utility_selection",
    "terminal_manual",
)


def compute_strategy_metrics(
    returns_net: List[float],
    returns_gross: List[float],
    equity_curve: List[float],
) -> Dict[str, float]:
    """Compute win rate, avg PnL, profit factor, max DD, Sharpe, and Sortino from trade returns."""
    n = len(returns_net)
    if n == 0:
        return {
            "win_rate_pct": 0.0,
            "avg_pnl_pct": 0.0,
            "profit_factor": 0.0,
            "max_drawdown_pct": 0.0,
            "sharpe_ratio": 0.0,
            "sortino_ratio": 0.0,
            "gross_return_pct": 0.0,
            "net_return_pct": 0.0,
        }

    arr = np.array(returns_net, dtype=float)
    wins = arr[arr > 0]
    losses = arr[arr < 0]
    win_rate = float(len(wins) / n) * 100.0
    avg_pnl = float(np.mean(arr)) * 100.0
    gross_wins = float(np.sum(wins))
    gross_losses = abs(float(np.sum(losses)))
    profit_factor = (gross_wins / gross_losses) if gross_losses > 1e-9 else (2.0 if gross_wins > 0 else 0.0)

    std = float(np.std(arr))
    down = arr[arr < 0]
    down_std = float(np.std(down)) if len(down) > 0 else 0.0
    sharpe = (float(np.mean(arr)) / std) * math.sqrt(min(252, max(1, n))) if std > 1e-9 else 0.0
    sortino = (float(np.mean(arr)) / down_std) * math.sqrt(min(252, max(1, n))) if down_std > 1e-9 else 0.0

    # Max drawdown from equity curve
    max_dd = 0.0
    if len(equity_curve) >= 2:
        eq = np.array(equity_curve, dtype=float)
        peaks = np.maximum.accumulate(eq)
        dds = (peaks - eq) / np.where(peaks > 0, peaks, 1.0)
        max_dd = float(np.max(dds)) * 100.0

    init_eq = equity_curve[0] if equity_curve else 1.0
    end_eq = equity_curve[-1] if equity_curve else 1.0
    net_ret = ((end_eq - init_eq) / init_eq) * 100.0 if init_eq > 0 else float(np.sum(arr) * 100.0)
    gross_ret = float(np.sum(returns_gross) * 100.0)

    return {
        "win_rate_pct": round(win_rate, 2),
        "avg_pnl_pct": round(avg_pnl, 3),
        "profit_factor": round(profit_factor, 2),
        "max_drawdown_pct": round(max_dd, 2),
        "sharpe_ratio": round(sharpe, 2),
        "sortino_ratio": round(sortino, 2),
        "gross_return_pct": round(gross_ret, 2),
        "net_return_pct": round(net_ret, 2),
    }


def upsert_strategy_performance(
    db: Session,
    strategy_name: str,
    period_label: str,
    total_signals: int,
    accepted_signals: int,
    rejected_signals: int,
    executed_trades: int,
    metrics: Dict[str, float],
    benchmark_name: str = "NIFTY50_PASSIVE",
    benchmark_return_pct: float = 0.0,
) -> StrategyPerformance:
    row = db.execute(
        select(StrategyPerformance).where(
            StrategyPerformance.strategy_name == strategy_name,
            StrategyPerformance.period_label == period_label,
        )
    ).scalar_one_or_none()
    if row is None:
        row = StrategyPerformance(
            strategy_name=strategy_name,
            period_label=period_label,
            benchmark_name=benchmark_name,
        )
        db.add(row)

    row.total_signals = total_signals
    row.accepted_signals = accepted_signals
    row.rejected_signals = rejected_signals
    row.executed_trades = executed_trades
    row.win_rate_pct = float(metrics.get("win_rate_pct", 0.0))
    row.avg_pnl_pct = float(metrics.get("avg_pnl_pct", 0.0))
    row.profit_factor = float(metrics.get("profit_factor", 0.0))
    row.max_drawdown_pct = float(metrics.get("max_drawdown_pct", 0.0))
    row.sharpe_ratio = float(metrics.get("sharpe_ratio", 0.0))
    row.sortino_ratio = float(metrics.get("sortino_ratio", 0.0))
    row.gross_return_pct = float(metrics.get("gross_return_pct", 0.0))
    row.net_return_pct = float(metrics.get("net_return_pct", 0.0))
    row.benchmark_return_pct = round(benchmark_return_pct, 2)
    row.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(row)
    return row


def get_strategy_leaderboard(db: Session, portfolio_id=None) -> Dict[str, object]:
    """Return both persisted strategy benchmark evaluations and live paper-order strategy stats."""
    # 1. Live paper trading stats by strategy_tag
    ord_stmt = select(PaperOrder)
    if portfolio_id is not None:
        ord_stmt = ord_stmt.where(PaperOrder.portfolio_id == portfolio_id)
    orders = db.execute(ord_stmt.order_by(desc(PaperOrder.created_at)).limit(500)).scalars().all()

    exec_stmt = select(PaperExecution, PaperOrder).join(PaperOrder, PaperExecution.order_id == PaperOrder.id)
    if portfolio_id is not None:
        exec_stmt = exec_stmt.where(PaperExecution.portfolio_id == portfolio_id)
    exec_rows = db.execute(exec_stmt).all()

    live_map: Dict[str, dict] = {}
    for o in orders:
        tag = o.strategy_tag or "terminal_manual"
        b = live_map.setdefault(
            tag,
            {
                "strategy_name": tag,
                "period_label": "LIVE_PAPER_DESK",
                "total_signals": 0,
                "accepted_signals": 0,
                "rejected_signals": 0,
                "executed_trades": 0,
                "realized_pnl_inr": 0.0,
                "wins": 0,
                "closed": 0,
            },
        )
        b["total_signals"] += 1
        if o.status == "REJECTED":
            b["rejected_signals"] += 1
        else:
            b["accepted_signals"] += 1

    for ex, ord_row in exec_rows:
        tag = ord_row.strategy_tag or "terminal_manual"
        if tag in live_map:
            live_map[tag]["executed_trades"] += 1
            if ex.side == "SELL":
                live_map[tag]["closed"] += 1
                live_map[tag]["realized_pnl_inr"] += float(ex.realized_pnl_inr)
                if ex.realized_pnl_inr > 0:
                    live_map[tag]["wins"] += 1

    live_strategies = [
        {
            **v,
            "win_rate_pct": round((v["wins"] / v["closed"]) * 100.0, 2) if v["closed"] else 0.0,
            "realized_pnl_inr": round(v["realized_pnl_inr"], 2),
        }
        for v in live_map.values()
    ]

    # 2. Historical validated / monitored strategies
    persisted = (
        db.execute(select(StrategyPerformance).order_by(desc(StrategyPerformance.sharpe_ratio)).limit(50))
        .scalars()
        .all()
    )
    validated_rows = [
        {
            "strategy_name": s.strategy_name,
            "benchmark_name": s.benchmark_name,
            "period_label": s.period_label,
            "total_signals": s.total_signals,
            "accepted_signals": s.accepted_signals,
            "rejected_signals": s.rejected_signals,
            "executed_trades": s.executed_trades,
            "win_rate_pct": s.win_rate_pct,
            "avg_pnl_pct": s.avg_pnl_pct,
            "profit_factor": s.profit_factor,
            "max_drawdown_pct": s.max_drawdown_pct,
            "sharpe_ratio": s.sharpe_ratio,
            "sortino_ratio": s.sortino_ratio,
            "gross_return_pct": s.gross_return_pct,
            "net_return_pct": s.net_return_pct,
            "benchmark_return_pct": s.benchmark_return_pct,
            "excess_vs_benchmark_pct": round(s.net_return_pct - s.benchmark_return_pct, 2),
            "updated_at": s.updated_at.isoformat(),
        }
        for s in persisted
    ]

    sig_total = len(db.execute(select(TradingSignal.id).limit(500)).scalars().all())
    return {
        "live_paper_strategies": live_strategies,
        "validated_strategies": validated_rows,
        "recent_signals_count": sig_total,
    }
