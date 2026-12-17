"""Stocks, Candles, and Technical Indicator Endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.helpers import ensure_snapshot, load_candles_df, resolve_stock
from app.db.models import Exchange, Stock
from app.db.session import get_db
from app.indicators.engine import compute_indicators, summarize_latest_indicators
from app.market_data.ingestion import get_provider

router = APIRouter(prefix="/stocks", tags=["Stocks & Technical Analysis"])


@router.get("")
def list_stocks(
    exchange: str | None = Query(default=None),
    sector: str | None = Query(default=None),
    instrument_type: str | None = Query(default=None),
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = select(Stock, Exchange).join(Exchange, Stock.exchange_id == Exchange.id).where(Stock.is_active == True)  # noqa: E712
    if exchange:
        stmt = stmt.where(Exchange.code == exchange.upper())
    if sector:
        stmt = stmt.where(Stock.sector.ilike(f"%{sector}%"))
    if instrument_type:
        stmt = stmt.where(Stock.instrument_type == instrument_type.upper())
    if search:
        stmt = stmt.where(Stock.symbol.ilike(f"%{search}%") | Stock.name.ilike(f"%{search}%"))

    rows = db.execute(stmt.order_by(Stock.instrument_type.desc(), Stock.symbol.asc())).all()
    items = []
    for stk, exch in rows:
        snap = ensure_snapshot(db, stk, exch.code)
        items.append(
            {
                "id": stk.id,
                "symbol": stk.symbol,
                "name": stk.name,
                "exchange": exch.code,
                "instrument_type": stk.instrument_type,
                "sector": stk.sector,
                "industry": stk.industry,
                "index_membership": stk.index_membership,
                "market_cap_cr": stk.market_cap_cr,
                "last_price": snap.last_price,
                "change": snap.change,
                "change_pct": snap.change_pct,
                "volume": snap.volume,
                "data_freshness": snap.data_freshness,
                "market_status": snap.market_status,
            }
        )
    return {"count": len(items), "items": items}


@router.get("/{symbol}")
def get_stock_detail(
    symbol: str,
    exchange: str = Query(default="NSE"),
    db: Session = Depends(get_db),
):
    stk, exch = resolve_stock(db, symbol, exchange)
    snap = ensure_snapshot(db, stk, exch.code)
    return {
        "id": stk.id,
        "symbol": stk.symbol,
        "name": stk.name,
        "exchange": exch.code,
        "isin": stk.isin,
        "instrument_type": stk.instrument_type,
        "sector": stk.sector,
        "industry": stk.industry,
        "index_membership": stk.index_membership,
        "market_cap_cr": stk.market_cap_cr,
        "snapshot": {
            "last_price": snap.last_price,
            "prev_close": snap.prev_close,
            "change": snap.change,
            "change_pct": snap.change_pct,
            "volume": snap.volume,
            "vwap": snap.vwap,
            "market_status": snap.market_status,
            "data_freshness": snap.data_freshness,
            "data_source": snap.data_source,
            "timestamp": snap.timestamp.isoformat(),
        },
    }


@router.get("/{symbol}/candles")
def get_stock_candles(
    symbol: str,
    exchange: str = Query(default="NSE"),
    timeframe: str = Query(default="1d"),
    limit: int = Query(default=250, ge=20, le=1000),
    db: Session = Depends(get_db),
):
    stk, exch = resolve_stock(db, symbol, exchange)
    df, freshness = load_candles_df(db, stk, exch.code, timeframe=timeframe, limit=limit)
    ind = compute_indicators(df)
    candles = []
    for _, r in ind.iterrows():
        candles.append(
            {
                "timestamp": r["timestamp"].isoformat(),
                "open": r["open"],
                "high": r["high"],
                "low": r["low"],
                "close": r["close"],
                "volume": int(r["volume"]),
                "vwap": None if r["vwap"] != r["vwap"] else round(float(r["vwap"]), 2),
                "sma_20": None if r["sma_20"] != r["sma_20"] else round(float(r["sma_20"]), 2),
                "sma_50": None if r["sma_50"] != r["sma_50"] else round(float(r["sma_50"]), 2),
                "ema_20": None if r["ema_20"] != r["ema_20"] else round(float(r["ema_20"]), 2),
                "bb_upper": None if r["bb_upper"] != r["bb_upper"] else round(float(r["bb_upper"]), 2),
                "bb_lower": None if r["bb_lower"] != r["bb_lower"] else round(float(r["bb_lower"]), 2),
            }
        )
    return {
        "symbol": stk.symbol,
        "exchange": exch.code,
        "timeframe": timeframe,
        "data_freshness": freshness.value,
        "count": len(candles),
        "candles": candles,
    }


@router.get("/{symbol}/indicators")
def get_stock_indicators(
    symbol: str,
    exchange: str = Query(default="NSE"),
    timeframe: str = Query(default="1d"),
    db: Session = Depends(get_db),
):
    stk, exch = resolve_stock(db, symbol, exchange)
    df, freshness = load_candles_df(db, stk, exch.code, timeframe=timeframe, limit=300)
    ind = compute_indicators(df)
    summary = summarize_latest_indicators(ind)
    return {
        "symbol": stk.symbol,
        "exchange": exch.code,
        "timeframe": timeframe,
        "data_freshness": freshness.value,
        "indicators": summary,
    }


@router.get("/{symbol}/corporate-actions")
def get_corporate_actions(
    symbol: str,
    exchange: str = Query(default="NSE"),
    db: Session = Depends(get_db),
):
    stk, exch = resolve_stock(db, symbol, exchange)
    provider = get_provider()
    actions = provider.fetch_corporate_actions(stk.symbol, exch.code)
    return {
        "symbol": stk.symbol,
        "exchange": exch.code,
        "data_source": provider.provider_name,
        "actions": [
            {
                "action_type": a.action_type,
                "ex_date": a.ex_date.isoformat(),
                "value": a.value,
            }
            for a in actions
        ],
    }
