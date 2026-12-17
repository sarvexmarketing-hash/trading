"""Market data ingestion orchestration, seeding, reliability checks & provider selection."""

from datetime import datetime, timedelta
from typing import Dict, List, Tuple

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.models import Exchange, HistoricalCandle, MarketSnapshot, Stock
from app.market_data.base import CandleDTO, DataFreshness, MarketDataProvider
from app.market_data.calendar import UTC, classify_data_freshness, get_market_status
from app.market_data.providers.demo_provider import DemoMarketDataProvider
from app.market_data.providers.nse_csv import NseCsvProvider
from app.market_data.providers.yahoo_nse import YahooDelayedProvider
from app.market_data.reliability import DataAlert, get_provider_monitor
from app.market_data.universe import DEFAULT_EXCHANGES, INDIAN_INSTRUMENTS
from app.market_data.validator import ValidationReport, validate_and_deduplicate_candles

logger = get_logger(__name__)


def get_provider(name: str | None = None) -> MarketDataProvider:
    settings = get_settings()
    choice = (name or settings.DEFAULT_MARKET_PROVIDER).lower()
    if choice == "yahoo_delayed":
        return YahooDelayedProvider()
    if choice == "nse_csv":
        return NseCsvProvider()
    return DemoMarketDataProvider()


def seed_exchanges_and_instruments(db: Session) -> Dict[str, int]:
    """Idempotently seed supported exchanges and Indian market instruments."""
    exch_map: Dict[str, Exchange] = {}
    for ex_data in DEFAULT_EXCHANGES:
        existing = db.execute(select(Exchange).where(Exchange.code == ex_data["code"])).scalar_one_or_none()
        if existing is None:
            existing = Exchange(**ex_data)
            db.add(existing)
            db.flush()
        exch_map[ex_data["code"]] = existing

    created_stocks = 0
    for spec in INDIAN_INSTRUMENTS:
        exch = exch_map[spec.exchange]
        existing_stock = db.execute(
            select(Stock).where(Stock.symbol == spec.symbol, Stock.exchange_id == exch.id)
        ).scalar_one_or_none()
        if existing_stock is None:
            db.add(
                Stock(
                    symbol=spec.symbol,
                    exchange_id=exch.id,
                    name=spec.name,
                    isin=spec.isin,
                    instrument_type=spec.instrument_type,
                    sector=spec.sector,
                    industry=spec.industry,
                    index_membership=spec.index_membership,
                    market_cap_cr=spec.market_cap_cr,
                )
            )
            created_stocks += 1
        elif existing_stock.sector != spec.sector:
            existing_stock.sector = spec.sector
    db.commit()
    return {"exchanges": len(exch_map), "created_stocks": created_stocks}


def upsert_candles(db: Session, stock_id: int, candles: List[CandleDTO]) -> int:
    """Persist validated candles with duplicate prevention across PostgreSQL and SQLite."""
    if not candles:
        return 0

    dialect = db.bind.dialect.name if db.bind else "postgresql"
    rows = [
        {
            "stock_id": stock_id,
            "timeframe": c.timeframe,
            "timestamp": c.timestamp,
            "open": c.open,
            "high": c.high,
            "low": c.low,
            "close": c.close,
            "adjusted_close": c.adjusted_close,
            "volume": min(int(c.volume), 2_100_000_000),
            "vwap": c.vwap,
            "data_source": c.data_source,
            "is_adjusted": c.is_adjusted,
        }
        for c in candles
    ]

    if dialect == "postgresql":
        stmt = pg_insert(HistoricalCandle).values(rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=["stock_id", "timeframe", "timestamp"],
            set_={
                "open": stmt.excluded.open,
                "high": stmt.excluded.high,
                "low": stmt.excluded.low,
                "close": stmt.excluded.close,
                "adjusted_close": stmt.excluded.adjusted_close,
                "volume": stmt.excluded.volume,
                "vwap": stmt.excluded.vwap,
                "data_source": stmt.excluded.data_source,
            },
        )
        db.execute(stmt)
        db.commit()
        return len(rows)

    for r in rows:
        existing = db.get(HistoricalCandle, (r["stock_id"], r["timeframe"], r["timestamp"]))
        if existing is None:
            db.add(HistoricalCandle(**r))
        else:
            existing.open = r["open"]
            existing.high = r["high"]
            existing.low = r["low"]
            existing.close = r["close"]
            existing.volume = r["volume"]
            existing.vwap = r["vwap"]
            existing.data_source = r["data_source"]
    db.commit()
    return len(rows)


def ingest_stock_history(
    db: Session,
    stock: Stock,
    exchange_code: str,
    timeframe: str = "1d",
    lookback_days: int = 750,
    provider_name: str | None = None,
) -> Tuple[int, ValidationReport]:
    """Ingest candles from configured provider. Never silently substitutes DEMO data on failure."""
    provider = get_provider(provider_name)
    monitor = get_provider_monitor()
    end = datetime.now(UTC)
    start = end - timedelta(days=lookback_days)

    try:
        raw_candles = provider.fetch_candles(stock.symbol, exchange_code, timeframe, start, end)
    except Exception as exc:
        monitor.add_alert(
            DataAlert(
                severity="CRITICAL",
                category="PROVIDER_FAILURE",
                symbol=stock.symbol,
                message=f"Ingestion failed via {provider.provider_name}: {exc}",
            )
        )
        return 0, ValidationReport(0, 0, 0, 0, [], [f"Provider {provider.provider_name} unavailable: {exc}"])

    valid_candles, report = validate_and_deduplicate_candles(
        raw_candles,
        exchange=exchange_code,
        timeframe=timeframe,
    )
    count = upsert_candles(db, stock.id, valid_candles)

    freshness = DataFreshness.UNAVAILABLE
    if valid_candles:
        freshness = classify_data_freshness(
            valid_candles[-1].timestamp,
            provider.default_freshness,
            timeframe=timeframe,
            daily_threshold_hours=96,
        )

    monitor.run_consistency_checks(stock.symbol, valid_candles, report, freshness)

    try:
        snap = provider.fetch_snapshot(stock.symbol, exchange_code)
        db.add(
            MarketSnapshot(
                stock_id=stock.id,
                timestamp=snap.timestamp,
                last_price=snap.last_price,
                prev_close=snap.prev_close,
                change=snap.change,
                change_pct=snap.change_pct,
                volume=snap.volume,
                vwap=snap.vwap,
                market_status=snap.market_status.value,
                data_freshness=snap.data_freshness.value,
                data_source=snap.data_source,
            )
        )
        db.commit()
    except Exception as exc:
        logger.warning(f"Snapshot fetch failed for {stock.symbol} ({provider.provider_name}): {exc}")
        if not provider.is_synthetic:
            monitor.add_alert(
                DataAlert(
                    severity="WARNING",
                    category="PROVIDER_FAILURE",
                    symbol=stock.symbol,
                    message=f"Snapshot unavailable from {provider.provider_name}: {exc}",
                )
            )
            db.add(
                MarketSnapshot(
                    stock_id=stock.id,
                    timestamp=datetime.now(UTC),
                    last_price=valid_candles[-1].close if valid_candles else 0.0,
                    prev_close=valid_candles[-2].close if len(valid_candles) >= 2 else 0.0,
                    change=0.0,
                    change_pct=0.0,
                    volume=valid_candles[-1].volume if valid_candles else 0,
                    vwap=valid_candles[-1].vwap if valid_candles else None,
                    market_status=get_market_status(exchange=exchange_code).value,
                    data_freshness=DataFreshness.UNAVAILABLE.value if not valid_candles else freshness.value,
                    data_source=provider.provider_name,
                )
            )
            db.commit()

    return count, report
