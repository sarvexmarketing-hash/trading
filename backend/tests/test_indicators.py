"""Tests for Technical Indicator Engine: Accuracy, Zero-Volume Edge Cases & Causal Zero Look-Ahead."""

from datetime import datetime, timedelta
import pandas as pd

from app.indicators.engine import compute_indicators, summarize_latest_indicators
from app.market_data.calendar import UTC
from app.market_data.providers.demo_provider import DemoMarketDataProvider


def test_indicators_zero_lookahead_invariance():
    """Modifying or truncating future bars after bar t must NEVER change indicators at bar t."""
    prov = DemoMarketDataProvider()
    end = datetime(2026, 12, 10, tzinfo=UTC)
    start = end - timedelta(days=400)
    candles = prov.fetch_candles("TCS", "NSE", "1d", start, end)
    df_full = pd.DataFrame(
        [
            {
                "timestamp": c.timestamp,
                "open": c.open,
                "high": c.high,
                "low": c.low,
                "close": c.close,
                "volume": c.volume,
            }
            for c in candles
        ]
    )

    cut = len(df_full) - 25
    df_prefix = df_full.iloc[:cut].copy()

    ind_full = compute_indicators(df_full)
    ind_prefix = compute_indicators(df_prefix)

    cols_to_check = [
        "sma_20", "sma_50", "ema_9", "ema_20", "rsi_14", "macd",
        "macd_hist", "bb_upper", "bb_lower", "atr_14", "obv", "support_level", "resistance_level",
    ]
    for col in cols_to_check:
        v_full = float(ind_full.iloc[cut - 1][col])
        v_pref = float(ind_prefix.iloc[cut - 1][col])
        assert abs(v_full - v_pref) < 1e-6, f"Look-ahead leak detected in {col}: {v_full} vs {v_pref}"


def test_indicators_handle_zero_volume_index():
    prov = DemoMarketDataProvider()
    end = datetime(2026, 12, 10, tzinfo=UTC)
    start = end - timedelta(days=350)
    candles = prov.fetch_candles("NIFTY50", "NSE", "1d", start, end)
    df = pd.DataFrame(
        [
            {
                "timestamp": c.timestamp,
                "open": c.open,
                "high": c.high,
                "low": c.low,
                "close": c.close,
                "volume": 0,  # Explicit zero-volume edge case
            }
            for c in candles
        ]
    )
    ind = compute_indicators(df)
    summary = summarize_latest_indicators(ind)
    assert summary["volume"]["relative_volume"] == 1.0
    assert summary["momentum"]["rsi_14"] is not None
    assert 0.0 <= summary["momentum"]["rsi_14"] <= 100.0
    assert summary["volatility"]["atr_14"] > 0
