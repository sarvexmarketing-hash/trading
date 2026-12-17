"""Explainable AI Trading Signals Endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.v1.helpers import load_candles_df, resolve_stock
from app.db.models import Exchange, Stock, TradingSignal
from app.db.session import get_db
from app.ml.registry import run_prediction_inference
from app.signals.generator import generate_trading_signal

router = APIRouter(prefix="/signals", tags=["Trading Signals"])


@router.get("")
def list_trading_signals(
    horizon: str = Query(default="1d"),
    symbol: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
):
    stmt = (
        select(TradingSignal, Stock)
        .join(Stock, TradingSignal.stock_id == Stock.id)
        .where(TradingSignal.horizon == horizon)
        .order_by(desc(TradingSignal.created_at))
        .limit(limit * 2)
    )
    if symbol:
        stmt = stmt.where(Stock.symbol == symbol.upper())

    rows = db.execute(stmt).all()
    items = []
    seen = set()
    for sig, stk in rows:
        if not symbol and stk.symbol in seen:
            continue
        seen.add(stk.symbol)
        items.append(
            {
                "signal_id": str(sig.id),
                "symbol": stk.symbol,
                "name": stk.name,
                "sector": stk.sector,
                "classification": sig.classification,
                "horizon": sig.horizon,
                "reference_price": sig.reference_price,
                "predicted_direction": sig.predicted_direction,
                "expected_return_range_pct": [sig.expected_return_low, sig.expected_return_high],
                "prob_positive_return": sig.prob_positive,
                "entry_zone": [sig.entry_zone_low, sig.entry_zone_high],
                "stop_loss": sig.stop_loss,
                "target_1": sig.target_1,
                "target_2": sig.target_2,
                "risk_reward_ratio": sig.risk_reward_ratio,
                "volatility_level": sig.volatility_level,
                "supporting_indicators": sig.supporting_indicators,
                "model_agreement": sig.model_agreement,
                "prediction_timestamp": sig.prediction_timestamp.isoformat(),
                "data_freshness": sig.data_freshness,
                "risk_approved": sig.risk_approved,
                "risk_rejection_reason": sig.risk_rejection_reason,
                "explanation": sig.explanation,
            }
        )
        if len(items) >= limit:
            break

    return {"horizon": horizon, "count": len(items), "signals": items}


@router.post("/generate/{symbol}")
def generate_signal_for_symbol(
    symbol: str,
    exchange: str = Query(default="NSE"),
    horizon: str = Query(default="1d"),
    db: Session = Depends(get_db),
):
    stk, exch = resolve_stock(db, symbol, exchange)
    df, freshness = load_candles_df(db, stk, exch.code, timeframe="1d", limit=500)
    pred = run_prediction_inference(db, stk, df, horizon=horizon, data_freshness=freshness, persist=True)
    signal = generate_trading_signal(db, stk, pred, persist=True)
    return signal
