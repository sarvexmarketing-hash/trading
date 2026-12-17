"""Leakage-free feature engineering pipeline (Phase 1-8 core + Phase 9 advanced features)."""

from typing import List, Optional, Tuple
import numpy as np
import pandas as pd

from app.indicators.engine import compute_indicators
from app.quant.regime import detect_market_regimes
from app.quant.volatility import compute_ewma_vol_series

FEATURE_COLUMNS: List[str] = [
    "ret_1",
    "ret_3",
    "ret_5",
    "ret_10",
    "ret_20",
    "dist_sma_20",
    "dist_sma_50",
    "dist_ema_9",
    "ema_9_20_spread",
    "sma_20_50_spread",
    "rsi_14_norm",
    "macd_norm",
    "macd_hist_norm",
    "stoch_k_norm",
    "roc_10",
    "bb_pos",
    "bb_width",
    "atr_pct",
    "hist_vol_20",
    "rel_volume",
    "dist_vwap",
    "dist_support",
    "dist_resistance",
    "trend_strength_norm",
    "breakout_up",
    "breakout_down",
    "momentum_divergence",
    "intraday_range_pct",
    "body_pct",
]

PHASE9_EXTRA_FEATURES: List[str] = [
    "ret_2",
    "ret_60",
    "mom_accel_5_20",
    "vol_ratio_5_20",
    "ewma_vol_norm",
    "parkinson_vol_20",
    "vol_zscore_20",
    "vwap_vol_pressure",
    "overnight_gap_pct",
    "gap_fill_ratio",
    "up_days_ratio_10",
    "autocorr_ret_10",
    "hurst_proxy_20",
    "rs_vs_nifty_5",
    "rs_vs_nifty_20",
    "corr_nifty_20",
    "beta_nifty_60",
    "rs_vs_sector_20",
    "sector_mom_20",
    "mkt_breadth_sma20",
    "regime_bull_prob",
    "regime_bear_prob",
]

ADVANCED_FEATURE_COLUMNS: List[str] = FEATURE_COLUMNS + PHASE9_EXTRA_FEATURES


def _base_features(ind: pd.DataFrame) -> pd.DataFrame:
    close = ind["close"].astype(float)
    eps = 1e-8

    feat = pd.DataFrame(index=ind.index)
    feat["timestamp"] = ind["timestamp"]
    feat["close"] = close

    feat["ret_1"] = close.pct_change(1)
    feat["ret_3"] = close.pct_change(3)
    feat["ret_5"] = close.pct_change(5)
    feat["ret_10"] = close.pct_change(10)
    feat["ret_20"] = close.pct_change(20)

    feat["dist_sma_20"] = (close - ind["sma_20"]) / (ind["sma_20"] + eps)
    feat["dist_sma_50"] = (close - ind["sma_50"]) / (ind["sma_50"] + eps)
    feat["dist_ema_9"] = (close - ind["ema_9"]) / (ind["ema_9"] + eps)
    feat["ema_9_20_spread"] = (ind["ema_9"] - ind["ema_20"]) / (close + eps)
    feat["sma_20_50_spread"] = (ind["sma_20"] - ind["sma_50"]) / (close + eps)

    feat["rsi_14_norm"] = (ind["rsi_14"] - 50.0) / 50.0
    feat["macd_norm"] = ind["macd"] / (close + eps)
    feat["macd_hist_norm"] = ind["macd_hist"] / (close + eps)
    feat["stoch_k_norm"] = (ind["stoch_k"] - 50.0) / 50.0
    feat["roc_10"] = ind["roc_10"] / 100.0

    bb_span = (ind["bb_upper"] - ind["bb_lower"]).replace(0.0, np.nan)
    feat["bb_pos"] = (close - ind["bb_lower"]) / bb_span
    feat["bb_width"] = bb_span / (ind["bb_middle"] + eps)
    feat["atr_pct"] = ind["atr_14"] / (close + eps)
    feat["hist_vol_20"] = ind["hist_volatility_20"] / 100.0

    feat["rel_volume"] = np.log1p(ind["relative_volume"].clip(lower=0.0))
    feat["dist_vwap"] = (close - ind["vwap"]) / (ind["vwap"] + eps)
    feat["dist_support"] = (close - ind["support_level"]) / (close + eps)
    feat["dist_resistance"] = (ind["resistance_level"] - close) / (close + eps)
    feat["trend_strength_norm"] = ind["trend_strength"] / 100.0
    feat["breakout_up"] = ind["breakout_up"].astype(float)
    feat["breakout_down"] = ind["breakout_down"].astype(float)
    feat["momentum_divergence"] = ind["momentum_divergence"].astype(float)
    feat["intraday_range_pct"] = (ind["high"] - ind["low"]) / (close + eps)
    feat["body_pct"] = (close - ind["open"]) / (close + eps)
    return feat


def build_feature_matrix(
    ohlcv_df: pd.DataFrame,
    horizon_bars: int = 1,
    include_targets: bool = True,
) -> Tuple[pd.DataFrame, pd.Series | None, pd.Series | None]:
    """Original 29-feature causal matrix (preserved for backward compatibility)."""
    ind = compute_indicators(ohlcv_df)
    if ind.empty:
        return pd.DataFrame(columns=FEATURE_COLUMNS), None, None

    feat = _base_features(ind)
    close = ind["close"].astype(float)

    if not include_targets:
        clean_feat = feat.dropna(subset=FEATURE_COLUMNS).reset_index(drop=True)
        return clean_feat, None, None

    future_return = (close.shift(-horizon_bars) - close) / close
    future_dir = (future_return > 0.0).astype(int)

    combined = feat.copy()
    combined["target_return"] = future_return
    combined["target_dir"] = future_dir
    combined = combined.dropna(subset=FEATURE_COLUMNS + ["target_return"]).reset_index(drop=True)

    y_dir = combined.pop("target_dir")
    y_ret = combined.pop("target_return")
    return combined, y_dir, y_ret


def build_advanced_feature_matrix(
    ohlcv_df: pd.DataFrame,
    market_df: Optional[pd.DataFrame] = None,
    sector_series: Optional[pd.Series] = None,
    breadth_series: Optional[pd.Series] = None,
    horizon_bars: int = 1,
    include_targets: bool = True,
) -> Tuple[pd.DataFrame, pd.Series | None, pd.Series | None]:
    """Phase 9 51-feature strictly causal matrix with Regime, Sector, Volatility & Breadth."""
    ind = compute_indicators(ohlcv_df)
    if ind.empty or len(ind) < 70:
        return pd.DataFrame(columns=ADVANCED_FEATURE_COLUMNS), None, None

    feat = _base_features(ind)
    close = ind["close"].astype(float)
    open_p = ind["open"].astype(float)
    high = ind["high"].astype(float)
    low = ind["low"].astype(float)
    vol = ind["volume"].astype(float)
    eps = 1e-8

    # 1. Multi-timeframe momentum & persistence
    feat["ret_2"] = close.pct_change(2)
    feat["ret_60"] = close.pct_change(60)
    feat["mom_accel_5_20"] = feat["ret_5"] - (feat["ret_20"] / 4.0)

    log_ret = np.log(close / close.shift(1).replace(0.0, np.nan))
    vol_5 = log_ret.rolling(5, min_periods=5).std() * np.sqrt(252.0)
    feat["vol_ratio_5_20"] = (vol_5 / feat["hist_vol_20"].replace(0.0, np.nan)).fillna(1.0).clip(0.3, 3.0)
    feat["ewma_vol_norm"] = (compute_ewma_vol_series(log_ret.fillna(0.0)) / 100.0).clip(0.02, 1.5)

    hl_sq = np.log(high / low.replace(0.0, np.nan)) ** 2
    feat["parkinson_vol_20"] = (
        np.sqrt((hl_sq.rolling(20, min_periods=10).mean() / (4.0 * np.log(2.0))).clip(lower=0.0)) * np.sqrt(252.0)
    ).fillna(feat["hist_vol_20"])

    # 2. Volume anomalies & Gap analysis
    v_mean = vol.rolling(20, min_periods=10).mean()
    v_std = vol.rolling(20, min_periods=10).std().replace(0.0, np.nan)
    feat["vol_zscore_20"] = ((vol - v_mean) / v_std).fillna(0.0).clip(-3.0, 5.0)
    feat["vwap_vol_pressure"] = feat["dist_vwap"] * feat["rel_volume"]

    prev_close = close.shift(1)
    feat["overnight_gap_pct"] = ((open_p - prev_close) / (prev_close + eps)).fillna(0.0).clip(-0.15, 0.15)
    bar_span = (high - low).replace(0.0, np.nan)
    feat["gap_fill_ratio"] = ((close - open_p) / bar_span).fillna(0.0).clip(-1.0, 1.0)

    # 3. Trend persistence (Up-days ratio, 1-lag autocorr, variance-ratio Hurst proxy)
    feat["up_days_ratio_10"] = (feat["ret_1"] > 0).astype(float).rolling(10, min_periods=5).mean()
    feat["autocorr_ret_10"] = feat["ret_1"].rolling(15, min_periods=10).apply(
        lambda x: float(pd.Series(x).autocorr(lag=1)) if np.std(x) > 1e-8 else 0.0,
        raw=True,
    ).fillna(0.0)
    var_5 = log_ret.rolling(20, min_periods=15).apply(lambda x: np.var(pd.Series(x).rolling(5).sum().dropna()), raw=True)
    var_1 = log_ret.rolling(20, min_periods=15).var()
    vr = (var_5 / (5.0 * var_1.replace(0.0, np.nan))).fillna(1.0).clip(0.2, 3.0)
    feat["hurst_proxy_20"] = np.log2(vr) * 0.5 + 0.5

    # 4. Cross-Asset Index, Sector & Regime alignment (strictly causal by timestamp!)
    if market_df is not None and len(market_df) >= 70:
        mkt = market_df.sort_values("timestamp").copy()
        mkt_close = mkt.set_index("timestamp")["close"].astype(float)
        mkt_aligned = feat["timestamp"].map(mkt_close.to_dict()).ffill()
        mkt_ret_1 = mkt_aligned.pct_change(1).fillna(0.0)
        mkt_ret_5 = mkt_aligned.pct_change(5).fillna(0.0)
        mkt_ret_20 = mkt_aligned.pct_change(20).fillna(0.0)

        feat["rs_vs_nifty_5"] = (feat["ret_5"] - mkt_ret_5).fillna(0.0)
        feat["rs_vs_nifty_20"] = (feat["ret_20"] - mkt_ret_20).fillna(0.0)
        feat["corr_nifty_20"] = feat["ret_1"].rolling(20, min_periods=10).corr(mkt_ret_1).fillna(0.5).clip(-1.0, 1.0)
        cov_60 = feat["ret_1"].rolling(60, min_periods=20).cov(mkt_ret_1)
        var_m_60 = mkt_ret_1.rolling(60, min_periods=20).var().replace(0.0, np.nan)
        feat["beta_nifty_60"] = (cov_60 / var_m_60).fillna(1.0).clip(-1.0, 3.0)

        reg_df = detect_market_regimes(mkt, breadth_series=breadth_series)
        if not reg_df.empty:
            bull_map = dict(zip(reg_df["timestamp"], reg_df["hmm_bull_prob"]))
            bear_map = dict(zip(reg_df["timestamp"], reg_df["hmm_bear_prob"]))
            feat["regime_bull_prob"] = feat["timestamp"].map(bull_map).ffill().fillna(0.33)
            feat["regime_bear_prob"] = feat["timestamp"].map(bear_map).ffill().fillna(0.33)
        else:
            feat["regime_bull_prob"] = 0.33
            feat["regime_bear_prob"] = 0.33
    else:
        feat["rs_vs_nifty_5"] = 0.0
        feat["rs_vs_nifty_20"] = 0.0
        feat["corr_nifty_20"] = 0.5
        feat["beta_nifty_60"] = 1.0
        feat["regime_bull_prob"] = 0.33
        feat["regime_bear_prob"] = 0.33

    if sector_series is not None and not sector_series.empty:
        sec_aligned = feat["timestamp"].map(sector_series.to_dict()).ffill()
        sec_ret_20 = sec_aligned.pct_change(20).fillna(0.0)
        feat["sector_mom_20"] = sec_ret_20
        feat["rs_vs_sector_20"] = (feat["ret_20"] - sec_ret_20).fillna(0.0)
    else:
        feat["sector_mom_20"] = 0.0
        feat["rs_vs_sector_20"] = 0.0

    if breadth_series is not None and not breadth_series.empty:
        feat["mkt_breadth_sma20"] = (feat["timestamp"].map(breadth_series.to_dict()).ffill().fillna(50.0)) / 100.0
    else:
        feat["mkt_breadth_sma20"] = 0.5

    if not include_targets:
        clean_feat = feat.dropna(subset=ADVANCED_FEATURE_COLUMNS).reset_index(drop=True)
        return clean_feat, None, None

    future_return = (close.shift(-horizon_bars) - close) / close
    future_dir = (future_return > 0.0).astype(int)

    combined = feat.copy()
    combined["target_return"] = future_return
    combined["target_dir"] = future_dir
    combined = combined.dropna(subset=ADVANCED_FEATURE_COLUMNS + ["target_return"]).reset_index(drop=True)

    y_dir = combined.pop("target_dir")
    y_ret = combined.pop("target_return")
    return combined, y_dir, y_ret
