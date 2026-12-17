"""Market Overview Endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.v1.helpers import ensure_snapshot, load_candles_df
from app.core.cache import get_cache
from app.db.models import Exchange, Prediction, Stock, TradingSignal
from app.db.session import get_db
from app.market_data.calendar import INDIA_MARKET_HOLIDAYS, get_market_status
from app.market_data.reliability import get_provider_monitor
from app.news.service import get_news_intelligence

router = APIRouter(prefix="/market", tags=["Market Overview"])


@router.get("/overview")
def get_market_overview(db: Session = Depends(get_db)):
    cache = get_cache()
    cached = cache.get_json("market_overview_v1")
    if cached is not None:
        return cached

    # Indices: NIFTY50, SENSEX, NIFTYBANK, NIFTYIT
    index_symbols = ["NIFTY50", "SENSEX", "NIFTYBANK", "NIFTYMIDCAP100", "NIFTYIT"]
    indices = []
    for sym in index_symbols:
        row = db.execute(
            select(Stock, Exchange).join(Exchange, Stock.exchange_id == Exchange.id).where(Stock.symbol == sym)
        ).first()
        if row:
            stk, exch = row
            snap = ensure_snapshot(db, stk, exch.code)
            indices.append(
                {
                    "symbol": stk.symbol,
                    "name": stk.name,
                    "exchange": exch.code,
                    "last_price": snap.last_price,
                    "change": snap.change,
                    "change_pct": snap.change_pct,
                    "data_freshness": snap.data_freshness,
                    "timestamp": snap.timestamp.isoformat(),
                }
            )

    # Equities snapshot & sector performance
    eq_rows = db.execute(
        select(Stock, Exchange)
        .join(Exchange, Stock.exchange_id == Exchange.id)
        .where(Stock.instrument_type == "EQUITY", Exchange.code == "NSE", Stock.is_active == True)  # noqa: E712
    ).all()

    sector_changes: dict[str, list[float]] = {}
    movers = []
    for stk, exch in eq_rows:
        snap = ensure_snapshot(db, stk, exch.code)
        sector_changes.setdefault(stk.sector, []).append(snap.change_pct)
        movers.append(
            {
                "symbol": stk.symbol,
                "name": stk.name,
                "sector": stk.sector,
                "last_price": snap.last_price,
                "change_pct": snap.change_pct,
                "volume": snap.volume,
                "data_freshness": snap.data_freshness,
            }
        )

    sector_perf = [
        {"sector": sec, "avg_change_pct": round(sum(vals) / len(vals), 2), "count": len(vals)}
        for sec, vals in sector_changes.items()
    ]
    sector_perf.sort(key=lambda x: x["avg_change_pct"], reverse=True)

    # NIFTY50 chart series (last 90 daily candles)
    nifty_row = db.execute(
        select(Stock, Exchange).join(Exchange, Stock.exchange_id == Exchange.id).where(Stock.symbol == "NIFTY50")
    ).first()
    nifty_series = []
    if nifty_row:
        df, _ = load_candles_df(db, nifty_row[0], nifty_row[1].code, timeframe="1d", limit=90)
        if not df.empty:
            nifty_series = [
                {"timestamp": r["timestamp"].isoformat(), "close": r["close"], "open": r["open"], "high": r["high"], "low": r["low"]}
                for _, r in df.iterrows()
            ]

    # Latest Trading Signals summary
    recent_signals = db.execute(
        select(TradingSignal, Stock)
        .join(Stock, TradingSignal.stock_id == Stock.id)
        .order_by(desc(TradingSignal.created_at))
        .limit(12)
    ).all()

    bullish_opps = []
    bearish_opps = []
    recent_signal_list = []
    seen_bull, seen_bear = set(), set()

    for sig, stk in recent_signals:
        item = {
            "symbol": stk.symbol,
            "classification": sig.classification,
            "horizon": sig.horizon,
            "reference_price": sig.reference_price,
            "prob_positive": sig.prob_positive,
            "expected_return_range": [sig.expected_return_low, sig.expected_return_high],
            "risk_reward": sig.risk_reward_ratio,
            "data_freshness": sig.data_freshness,
            "risk_approved": sig.risk_approved,
            "prediction_timestamp": sig.prediction_timestamp.isoformat(),
        }
        recent_signal_list.append(item)
        if "BULLISH" in sig.classification and stk.symbol not in seen_bull:
            bullish_opps.append(item)
            seen_bull.add(stk.symbol)
        elif "BEARISH" in sig.classification and stk.symbol not in seen_bear:
            bearish_opps.append(item)
            seen_bear.add(stk.symbol)

    # Realized matured prediction accuracy (never uses unmatured predictions)
    matured = db.execute(
        select(Prediction).where(Prediction.is_matured == True, Prediction.was_direction_correct.is_not(None))  # noqa: E712
    ).scalars().all()
    matured_acc = (
        round(sum(1 for p in matured if p.was_direction_correct) / len(matured) * 100.0, 2)
        if matured
        else None
    )

    news_info = get_news_intelligence(db, limit=6)
    upcoming_holidays = sorted([d.isoformat() for d in INDIA_MARKET_HOLIDAYS if d.year == 2026])[:5]

    payload = {
        "market_status": get_market_status(exchange="NSE").value,
        "data_freshness": indices[0]["data_freshness"] if indices else "DEMO",
        "indices": indices,
        "nifty_chart": nifty_series,
        "sector_performance": sector_perf,
        "top_gainers": sorted(movers, key=lambda x: x["change_pct"], reverse=True)[:5],
        "top_losers": sorted(movers, key=lambda x: x["change_pct"])[:5],
        "top_bullish_opportunities": bullish_opps[:5],
        "top_bearish_opportunities": bearish_opps[:5],
        "recent_signals": recent_signal_list[:8],
        "matured_prediction_accuracy_pct": matured_acc,
        "matured_prediction_count": len(matured),
        "news_sentiment_highlights": news_info["articles"][:4],
        "upcoming_market_holidays": upcoming_holidays,
    }
    cache.set_json("market_overview_v1", payload, ttl_seconds=20)
    return payload


@router.get("/reliability")
def get_market_data_reliability(db: Session = Depends(get_db)):
    """Provider health monitoring, latency, stale/missing-candle alerts & market session status."""
    from app.db.models import MarketDataHealthLog

    mon = get_provider_monitor()
    mon.persist_health_snapshot(db)
    data = mon.summary()
    logs = (
        db.execute(select(MarketDataHealthLog).order_by(desc(MarketDataHealthLog.checked_at)).limit(30))
        .scalars()
        .all()
    )
    data["health_history"] = [
        {
            "provider_name": r.provider_name,
            "status": r.status,
            "latency_ms": r.latency_ms,
            "consecutive_failures": r.consecutive_failures,
            "error_message": r.error_message,
            "checked_at": r.checked_at.isoformat(),
        }
        for r in logs
    ]
    return data
