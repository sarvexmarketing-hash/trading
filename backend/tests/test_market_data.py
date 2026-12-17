"""Tests for Market Data Ingestion, Calendar, Validation, Corporate Actions, and Freshness."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.market_data.base import CandleDTO, DataFreshness, MarketStatus
from app.market_data.calendar import (
    UTC,
    classify_data_freshness,
    get_market_status,
    is_market_holiday,
    normalize_utc,
)
from app.market_data.providers.demo_provider import DemoMarketDataProvider
from app.market_data.validator import (
    apply_corporate_action_adjustment,
    validate_and_deduplicate_candles,
)


def test_holiday_and_market_status():
    # Republic Day Jan 26, 2026 is a holiday
    assert is_market_holiday(datetime(2026, 1, 26).date(), "NSE") is True
    ist = ZoneInfo("Asia/Kolkata")
    holiday_dt = datetime(2026, 1, 26, 11, 0, tzinfo=ist)
    assert get_market_status(holiday_dt, "NSE") == MarketStatus.HOLIDAY

    # Normal Monday at 10:30 IST -> OPEN
    open_dt = datetime(2026, 12, 14, 10, 30, tzinfo=ist)
    assert get_market_status(open_dt, "NSE") == MarketStatus.OPEN

    # Normal Monday at 09:04 IST -> PRE_OPEN
    pre_dt = datetime(2026, 12, 14, 9, 4, tzinfo=ist)
    assert get_market_status(pre_dt, "NSE") == MarketStatus.PRE_OPEN


def test_stale_data_detection_and_demo_label():
    now = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    old_intraday = now - timedelta(minutes=30)
    assert classify_data_freshness(old_intraday, DataFreshness.LIVE, "5m", now=now) == DataFreshness.STALE
    assert classify_data_freshness(old_intraday, DataFreshness.DEMO, "5m", now=now) == DataFreshness.DEMO


def test_validation_dedup_missing_candles_and_corporate_action():
    ist = ZoneInfo("Asia/Kolkata")
    t1 = datetime(2026, 12, 7, 15, 30, tzinfo=ist)   # Mon
    t2 = datetime(2026, 12, 7, 15, 30, tzinfo=ist)   # Duplicate Mon
    t3 = datetime(2026, 12, 9, 15, 30, tzinfo=ist)   # Wed (missing Tue Dec 8)
    t_bad = datetime(2026, 12, 10, 15, 30, tzinfo=ist)

    raw = [
        CandleDTO("RELIANCE", "NSE", "1d", t1, 100, 105, 98, 103, 1000, None, "test"),
        CandleDTO("RELIANCE", "NSE", "1d", t2, 100, 105, 98, 103, 1000, None, "test"),
        CandleDTO("RELIANCE", "NSE", "1d", t3, 103, 108, 101, 107, 1200, None, "test"),
        # Invalid candle: high < low
        CandleDTO("RELIANCE", "NSE", "1d", t_bad, 100, 90, 110, 100, 500, None, "test"),
    ]
    valid, report = validate_and_deduplicate_candles(raw, exchange="NSE", timeframe="1d")
    assert report.valid_count == 2
    assert report.duplicates_removed == 1
    assert report.invalid_removed == 1
    assert len(report.missing_timestamps) == 1
    assert valid[0].timestamp.tzinfo == UTC

    # Corporate action 1:2 split on Dec 8 -> pre-Dec 8 prices halved, volume doubled
    adj = apply_corporate_action_adjustment(valid, normalize_utc(datetime(2026, 12, 8, 9, 0, tzinfo=ist)), ratio=0.5)
    assert adj[0].close == 51.5
    assert adj[0].volume == 2000
    assert adj[1].close == 107.0


def test_demo_provider_explicitly_labeled():
    prov = DemoMarketDataProvider()
    snap = prov.fetch_snapshot("RELIANCE", "NSE")
    assert snap.data_freshness == DataFreshness.DEMO
    assert snap.data_source == "demo_nse_fixture"
    assert snap.last_price > 0
