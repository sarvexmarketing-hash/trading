"""Market calendar, IST/UTC timezone normalization, trading session and holiday awareness."""

from datetime import date, datetime, time, timedelta, timezone
from typing import Dict, Set
from zoneinfo import ZoneInfo

from app.market_data.base import DataFreshness, MarketStatus

IST = ZoneInfo("Asia/Kolkata")
UTC = timezone.utc

# Exchange configs (extensible for US / Crypto)
EXCHANGE_SCHEDULES: Dict[str, dict] = {
    "NSE": {
        "tz": IST,
        "pre_open_start": time(9, 0),
        "open": time(9, 15),
        "close": time(15, 30),
        "weekends": {5, 6},  # Sat, Sun
    },
    "BSE": {
        "tz": IST,
        "pre_open_start": time(9, 0),
        "open": time(9, 15),
        "close": time(15, 30),
        "weekends": {5, 6},
    },
    "NASDAQ": {
        "tz": ZoneInfo("America/New_York"),
        "pre_open_start": time(9, 0),
        "open": time(9, 30),
        "close": time(16, 0),
        "weekends": {5, 6},
    },
    "CRYPTO": {
        "tz": UTC,
        "pre_open_start": time(0, 0),
        "open": time(0, 0),
        "close": time(23, 59, 59),
        "weekends": set(),
    },
}

# Representative NSE/BSE trading holidays (2025-2026)
INDIA_MARKET_HOLIDAYS: Set[date] = {
    date(2025, 1, 26),
    date(2025, 2, 26),
    date(2025, 3, 14),
    date(2025, 3, 31),
    date(2025, 4, 10),
    date(2025, 4, 14),
    date(2025, 4, 18),
    date(2025, 5, 1),
    date(2025, 8, 15),
    date(2025, 8, 27),
    date(2025, 10, 2),
    date(2025, 10, 21),
    date(2025, 10, 22),
    date(2025, 11, 5),
    date(2025, 12, 25),
    date(2026, 1, 26),
    date(2026, 3, 3),
    date(2026, 3, 20),
    date(2026, 4, 3),
    date(2026, 4, 14),
    date(2026, 5, 1),
    date(2026, 5, 28),
    date(2026, 6, 26),
    date(2026, 8, 15),
    date(2026, 9, 14),
    date(2026, 10, 2),
    date(2026, 11, 9),
    date(2026, 11, 24),
    date(2026, 12, 25),
}


def normalize_utc(dt: datetime, source_tz: ZoneInfo | timezone = IST) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=source_tz)
    return dt.astimezone(UTC)


def is_market_holiday(d: date, exchange: str = "NSE") -> bool:
    if exchange in ("NSE", "BSE"):
        return d in INDIA_MARKET_HOLIDAYS
    return False


def is_trading_day(d: date, exchange: str = "NSE") -> bool:
    sched = EXCHANGE_SCHEDULES.get(exchange, EXCHANGE_SCHEDULES["NSE"])
    if d.weekday() in sched["weekends"]:
        return False
    return not is_market_holiday(d, exchange)


def get_market_status(at_time: datetime | None = None, exchange: str = "NSE") -> MarketStatus:
    sched = EXCHANGE_SCHEDULES.get(exchange, EXCHANGE_SCHEDULES["NSE"])
    tz = sched["tz"]
    now_local = (at_time or datetime.now(UTC)).astimezone(tz)
    d = now_local.date()

    if d.weekday() in sched["weekends"]:
        return MarketStatus.CLOSED
    if is_market_holiday(d, exchange):
        return MarketStatus.HOLIDAY

    t = now_local.time()
    if sched["pre_open_start"] <= t < sched["open"]:
        return MarketStatus.PRE_OPEN
    if sched["open"] <= t <= sched["close"]:
        return MarketStatus.OPEN
    return MarketStatus.CLOSED


def classify_data_freshness(
    source_timestamp: datetime,
    provider_freshness: DataFreshness,
    timeframe: str = "1d",
    now: datetime | None = None,
    intraday_threshold_minutes: int = 15,
    daily_threshold_hours: int = 36,
) -> DataFreshness:
    """Detect stale data honestly; DEMO stays DEMO unless explicitly testing staleness."""
    if provider_freshness == DataFreshness.DEMO:
        return DataFreshness.DEMO

    ref = now or datetime.now(UTC)
    ts_utc = normalize_utc(source_timestamp)
    age = ref - ts_utc

    if timeframe in ("1m", "5m", "15m", "30m", "1h"):
        if age > timedelta(minutes=intraday_threshold_minutes):
            return DataFreshness.STALE
    else:
        if age > timedelta(hours=daily_threshold_hours):
            return DataFreshness.STALE
    return provider_freshness
