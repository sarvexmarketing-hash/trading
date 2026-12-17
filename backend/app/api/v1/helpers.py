"""Shared API data retrieval & candle-to-DataFrame helpers."""

from datetime import datetime, timedelta
from typing import Tuple

from fastapi import HTTPException
import pandas as pd
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Exchange, HistoricalCandle, MarketSnapshot, Stock
from app.market_data.base import DataFreshness, SUPPORTED_TIMEFRAMES
from app.market_data.calendar import UTC, get_market_status
from app.market_data.ingestion import get_provider, ingest_stock_history, upsert_candles
from app.market_data.validator import validate_and_deduplicate_candles


def resolve_stock(db: Session, symbol: str, exchange: str | None = None) -> Tuple[Stock, Exchange]:
    stmt = select(Stock, Exchange).join(Exchange, Stock.exchange_id == Exchange.id).where(Stock.symbol == symbol.upper())
    if exchange:
        stmt = stmt.where(Exchange.code == exchange.upper())
    row = db.execute(stmt.limit(1)).first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Stock '{symbol.upper()}' not found.")
    return row[0], row[1]


def load_candles_df(
    db: Session,
    stock: Stock,
    exchange_code: str,
    timeframe: str = "1d",
    limit: int = 400,
) -> Tuple[pd.DataFrame, DataFreshness]:
    if timeframe not in SUPPORTED_TIMEFRAMES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported timeframe '{timeframe}'. Must be one of {SUPPORTED_TIMEFRAMES}",
        )

    settings = get_settings()
    provider = get_provider()
    rows = db.execute(
        select(HistoricalCandle)
        .where(
            HistoricalCandle.stock_id == stock.id,
            HistoricalCandle.timeframe == timeframe,
        )
        .order_by(desc(HistoricalCandle.timestamp))
        .limit(limit)
    ).scalars().all()

    # If real provider is active, exclude old synthetic demo candles so real & demo never mix silently
    if not provider.is_synthetic and rows:
        rows = [r for r in rows if r.data_source != "demo_nse_fixture"]

    if len(rows) < 60:
        lookback = 850 if timeframe in ("1d", "1wk") else (55 if timeframe in ("5m", "15m", "30m") else (700 if timeframe == "1h" else 7))
        end = datetime.now(UTC)
        start = end - timedelta(days=lookback)
        try:
            raw = provider.fetch_candles(stock.symbol, exchange_code, timeframe, start, end)
            valid, _ = validate_and_deduplicate_candles(raw, exchange=exchange_code, timeframe=timeframe)
            upsert_candles(db, stock.id, valid)
            rows = db.execute(
                select(HistoricalCandle)
                .where(
                    HistoricalCandle.stock_id == stock.id,
                    HistoricalCandle.timeframe == timeframe,
                )
                .order_by(desc(HistoricalCandle.timestamp))
                .limit(limit)
            ).scalars().all()
            if not provider.is_synthetic:
                rows = [r for r in rows if r.data_source != "demo_nse_fixture"]
        except Exception:
            # Never silently substitute DEMO data when configured real provider fails
            if not provider.is_synthetic and not rows:
                return pd.DataFrame(), DataFreshness.UNAVAILABLE

    if not rows:
        return pd.DataFrame(), (DataFreshness.DEMO if provider.is_synthetic else DataFreshness.UNAVAILABLE)

    rows = list(reversed(rows))
    df = pd.DataFrame(
        [
            {
                "timestamp": r.timestamp,
                "open": r.open,
                "high": r.high,
                "low": r.low,
                "close": r.close,
                "volume": r.volume,
                "vwap": r.vwap,
                "data_source": r.data_source,
            }
            for r in rows
        ]
    )

    snap = db.execute(
        select(MarketSnapshot)
        .where(MarketSnapshot.stock_id == stock.id)
        .order_by(desc(MarketSnapshot.timestamp))
        .limit(1)
    ).scalar_one_or_none()

    if not provider.is_synthetic and snap and snap.data_source == "demo_nse_fixture":
        freshness = DataFreshness.DELAYED
    else:
        freshness = DataFreshness(snap.data_freshness) if snap else provider.default_freshness
    return df, freshness


def ensure_snapshot(db: Session, stock: Stock, exchange_code: str) -> MarketSnapshot:
    provider = get_provider()
    snap = db.execute(
        select(MarketSnapshot)
        .where(MarketSnapshot.stock_id == stock.id)
        .order_by(desc(MarketSnapshot.timestamp))
        .limit(1)
    ).scalar_one_or_none()

    if snap is None and provider.is_synthetic:
        snap_dto = provider.fetch_snapshot(stock.symbol, exchange_code)
        snap = MarketSnapshot(
            stock_id=stock.id,
            timestamp=snap_dto.timestamp,
            last_price=snap_dto.last_price,
            prev_close=snap_dto.prev_close,
            change=snap_dto.change,
            change_pct=snap_dto.change_pct,
            volume=snap_dto.volume,
            vwap=snap_dto.vwap,
            market_status=snap_dto.market_status.value,
            data_freshness=snap_dto.data_freshness.value,
            data_source=snap_dto.data_source,
        )
        db.add(snap)
        db.commit()
        return snap

    if snap is None or (not provider.is_synthetic and snap.data_source == "demo_nse_fixture"):
        ingest_stock_history(db, stock, exchange_code, timeframe="1d", lookback_days=750)
        snap = db.execute(
            select(MarketSnapshot)
            .where(MarketSnapshot.stock_id == stock.id)
            .order_by(desc(MarketSnapshot.timestamp))
            .limit(1)
        ).scalar_one_or_none()

    if snap is None or (not provider.is_synthetic and snap.data_source == "demo_nse_fixture"):
        return MarketSnapshot(
            stock_id=stock.id,
            timestamp=datetime.now(UTC),
            last_price=0.0,
            prev_close=0.0,
            change=0.0,
            change_pct=0.0,
            volume=0,
            market_status=get_market_status(exchange=exchange_code).value,
            data_freshness=DataFreshness.UNAVAILABLE.value if not provider.is_synthetic else DataFreshness.DEMO.value,
            data_source=provider.provider_name,
        )
    return snap
