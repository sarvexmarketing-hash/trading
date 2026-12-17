"""Strictly causal Technical Analysis Engine (zero look-ahead bias).

Every indicator at bar t depends exclusively on OHLCV data at timestamps <= t.
"""

from typing import Dict
import numpy as np
import pandas as pd


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Compute all required trend, momentum, volatility, volume, and structural indicators.

    Expects columns: ['timestamp', 'open', 'high', 'low', 'close', 'volume'] (sorted ascending).
    """
    if df.empty:
        return df.copy()

    out = df.sort_values("timestamp").reset_index(drop=True).copy()
    close = out["close"].astype(float)
    high = out["high"].astype(float)
    low = out["low"].astype(float)
    volume = out["volume"].astype(float)

    # 1. Trend Indicators
    out["sma_20"] = close.rolling(20, min_periods=20).mean()
    out["sma_50"] = close.rolling(50, min_periods=50).mean()
    out["sma_100"] = close.rolling(100, min_periods=100).mean()
    out["sma_200"] = close.rolling(200, min_periods=200).mean()

    out["ema_9"] = close.ewm(span=9, adjust=False, min_periods=9).mean()
    out["ema_20"] = close.ewm(span=20, adjust=False, min_periods=20).mean()
    out["ema_50"] = close.ewm(span=50, adjust=False, min_periods=50).mean()

    # 2. Momentum Indicators
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1.0 / 14.0, adjust=False, min_periods=14).mean()
    avg_loss = loss.ewm(alpha=1.0 / 14.0, adjust=False, min_periods=14).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    out["rsi_14"] = np.where(avg_loss == 0.0, 100.0, 100.0 - (100.0 / (1.0 + rs)))
    out.loc[close.index[:13], "rsi_14"] = np.nan

    ema_12 = close.ewm(span=12, adjust=False, min_periods=12).mean()
    ema_26 = close.ewm(span=26, adjust=False, min_periods=26).mean()
    out["macd"] = ema_12 - ema_26
    out["macd_signal"] = out["macd"].ewm(span=9, adjust=False, min_periods=9).mean()
    out["macd_hist"] = out["macd"] - out["macd_signal"]

    lowest_14 = low.rolling(14, min_periods=14).min()
    highest_14 = high.rolling(14, min_periods=14).max()
    denom = (highest_14 - lowest_14).replace(0.0, np.nan)
    out["stoch_k"] = ((close - lowest_14) / denom) * 100.0
    out["stoch_d"] = out["stoch_k"].rolling(3, min_periods=3).mean()

    out["roc_10"] = ((close - close.shift(10)) / close.shift(10).replace(0.0, np.nan)) * 100.0

    # 3. Volatility Indicators
    bb_mid = close.rolling(20, min_periods=20).mean()
    bb_std = close.rolling(20, min_periods=20).std(ddof=0)
    out["bb_middle"] = bb_mid
    out["bb_upper"] = bb_mid + 2.0 * bb_std
    out["bb_lower"] = bb_mid - 2.0 * bb_std

    prev_close = close.shift(1)
    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    out["atr_14"] = tr.ewm(alpha=1.0 / 14.0, adjust=False, min_periods=14).mean()

    log_ret = np.log(close / prev_close.replace(0.0, np.nan))
    out["hist_volatility_20"] = log_ret.rolling(20, min_periods=20).std(ddof=0) * np.sqrt(252.0) * 100.0

    # 4. Volume Indicators (safe when volume == 0 for indices)
    direction = np.sign(close.diff()).fillna(0.0)
    out["obv"] = (direction * volume).cumsum()

    typical_price = (high + low + close) / 3.0
    cum_vp = (typical_price * volume).rolling(20, min_periods=1).sum()
    cum_v = volume.rolling(20, min_periods=1).sum()
    out["vwap"] = np.where(cum_v > 0, cum_vp / cum_v, typical_price)

    out["volume_ma_20"] = volume.rolling(20, min_periods=20).mean()
    out["relative_volume"] = np.where(
        out["volume_ma_20"] > 0,
        volume / out["volume_ma_20"],
        1.0,
    )

    # 5. Causal Support & Resistance (20-bar & 50-bar trailing bounds, shifted by 0 — strictly <= t)
    rolling_low_20 = low.rolling(20, min_periods=10).min()
    rolling_high_20 = high.rolling(20, min_periods=10).max()
    rolling_low_50 = low.rolling(50, min_periods=20).min()
    rolling_high_50 = high.rolling(50, min_periods=20).max()
    out["support_level"] = 0.6 * rolling_low_20 + 0.4 * rolling_low_50.fillna(rolling_low_20)
    out["resistance_level"] = 0.6 * rolling_high_20 + 0.4 * rolling_high_50.fillna(rolling_high_20)

    # 6. Trend Strength (ADX-style 0-100 scale)
    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    atr_safe = out["atr_14"].replace(0.0, np.nan)
    plus_di = 100.0 * pd.Series(plus_dm, index=out.index).ewm(alpha=1.0 / 14.0, adjust=False).mean() / atr_safe
    minus_di = 100.0 * pd.Series(minus_dm, index=out.index).ewm(alpha=1.0 / 14.0, adjust=False).mean() / atr_safe
    dx = (100.0 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0.0, np.nan)).fillna(0.0)
    out["trend_strength"] = dx.ewm(alpha=1.0 / 14.0, adjust=False, min_periods=14).mean()

    # 7. Causal Breakout, Crossovers & Momentum Divergence Flags
    prior_high_20 = high.shift(1).rolling(20, min_periods=20).max()
    prior_low_20 = low.shift(1).rolling(20, min_periods=20).min()
    out["breakout_up"] = (close > prior_high_20).astype(int)
    out["breakout_down"] = (close < prior_low_20).astype(int)

    ema_diff = out["ema_9"] - out["ema_20"]
    out["ema_9_20_cross"] = np.where(
        (ema_diff > 0) & (ema_diff.shift(1) <= 0),
        1,
        np.where((ema_diff < 0) & (ema_diff.shift(1) >= 0), -1, 0),
    )
    sma_diff = out["sma_20"] - out["sma_50"]
    out["sma_20_50_cross"] = np.where(
        (sma_diff > 0) & (sma_diff.shift(1) <= 0),
        1,
        np.where((sma_diff < 0) & (sma_diff.shift(1) >= 0), -1, 0),
    )

    # Causal Momentum Divergence (10-bar price vs RSI slope divergence)
    price_10_chg = close - close.shift(10)
    rsi_10_chg = out["rsi_14"] - out["rsi_14"].shift(10)
    out["momentum_divergence"] = np.where(
        (price_10_chg < 0) & (rsi_10_chg > 3.0),
        1,  # Bullish divergence
        np.where((price_10_chg > 0) & (rsi_10_chg < -3.0), -1, 0),  # Bearish divergence
    )

    return out


def summarize_latest_indicators(ind_df: pd.DataFrame) -> Dict[str, object]:
    """Return a clean JSON-serializable snapshot of the latest indicator values."""
    if ind_df.empty:
        return {}
    row = ind_df.iloc[-1]

    def clean(val):
        if val is None or pd.isna(val) or np.isinf(val):
            return None
        return round(float(val), 4)

    close = float(row["close"])
    sma_20 = clean(row.get("sma_20"))
    sma_50 = clean(row.get("sma_50"))
    sma_200 = clean(row.get("sma_200"))
    rsi = clean(row.get("rsi_14"))
    macd_hist = clean(row.get("macd_hist"))

    trend_bias = "NEUTRAL"
    if sma_20 and sma_50:
        if close > sma_20 > sma_50:
            trend_bias = "BULLISH"
        elif close < sma_20 < sma_50:
            trend_bias = "BEARISH"

    return {
        "timestamp": row["timestamp"].isoformat() if hasattr(row["timestamp"], "isoformat") else str(row["timestamp"]),
        "close": round(close, 2),
        "trend": {
            "sma_20": sma_20,
            "sma_50": sma_50,
            "sma_100": clean(row.get("sma_100")),
            "sma_200": sma_200,
            "ema_9": clean(row.get("ema_9")),
            "ema_20": clean(row.get("ema_20")),
            "ema_50": clean(row.get("ema_50")),
            "bias": trend_bias,
            "trend_strength": clean(row.get("trend_strength")),
        },
        "momentum": {
            "rsi_14": rsi,
            "macd": clean(row.get("macd")),
            "macd_signal": clean(row.get("macd_signal")),
            "macd_hist": macd_hist,
            "stoch_k": clean(row.get("stoch_k")),
            "stoch_d": clean(row.get("stoch_d")),
            "roc_10": clean(row.get("roc_10")),
            "divergence": int(row.get("momentum_divergence", 0) or 0),
        },
        "volatility": {
            "bb_upper": clean(row.get("bb_upper")),
            "bb_middle": clean(row.get("bb_middle")),
            "bb_lower": clean(row.get("bb_lower")),
            "atr_14": clean(row.get("atr_14")),
            "hist_volatility_20": clean(row.get("hist_volatility_20")),
        },
        "volume": {
            "obv": clean(row.get("obv")),
            "vwap": clean(row.get("vwap")),
            "volume_ma_20": clean(row.get("volume_ma_20")),
            "relative_volume": clean(row.get("relative_volume")),
        },
        "levels": {
            "support_level": clean(row.get("support_level")),
            "resistance_level": clean(row.get("resistance_level")),
            "breakout_up": int(row.get("breakout_up", 0) or 0),
            "breakout_down": int(row.get("breakout_down", 0) or 0),
            "ema_9_20_cross": int(row.get("ema_9_20_cross", 0) or 0),
            "sma_20_50_cross": int(row.get("sma_20_50_cross", 0) or 0),
        },
    }
