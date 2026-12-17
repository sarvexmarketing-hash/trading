"""Module 4: Volatility Forecasting Engine (GARCH(1,1), EWMA, Realized Vol, Parkinson, ATR Forecast)."""

from typing import Dict, List
import numpy as np
import pandas as pd
from scipy.optimize import minimize

from app.indicators.engine import compute_indicators


def fit_garch_11(returns: np.ndarray) -> tuple[float, float, float, float]:
    """Fit stationary GARCH(1,1) via Gaussian MLE on historical percentage returns.

    Returns (omega, alpha, beta, next_day_annual_vol_pct).
    """
    r = np.asarray(returns, dtype=float) * 100.0  # percent returns for numerical stability
    if len(r) < 40 or np.std(r) < 1e-6:
        ann = float(np.std(returns) * np.sqrt(252.0) * 100.0) if len(returns) > 1 else 20.0
        return 0.05, 0.08, 0.87, round(max(5.0, ann), 2)

    var_emp = float(np.var(r))

    def neg_loglik(params: np.ndarray) -> float:
        omega, alpha, beta = params
        if omega <= 1e-6 or alpha < 0.0 or beta < 0.0 or (alpha + beta) >= 0.995:
            return 1e9
        T = len(r)
        h = np.empty(T, dtype=float)
        h[0] = var_emp
        for t in range(1, T):
            h[t] = omega + alpha * (r[t - 1] ** 2) + beta * h[t - 1]
            if h[t] <= 1e-8:
                h[t] = 1e-8
        return float(0.5 * np.sum(np.log(h) + (r ** 2) / h))

    init = np.array([max(1e-4, 0.05 * var_emp), 0.08, 0.87])
    res = minimize(
        neg_loglik,
        init,
        method="Nelder-Mead",
        options={"maxiter": 250},
    )
    if res.success:
        omega, alpha, beta = res.x
        if omega > 0 and alpha >= 0 and beta >= 0 and (alpha + beta) < 0.995:
            h_last = var_emp
            for t in range(1, len(r)):
                h_last = omega + alpha * (r[t - 1] ** 2) + beta * h_last
            h_next = omega + alpha * (r[-1] ** 2) + beta * h_last
            ann_vol = float(np.sqrt(max(h_next, 1e-6)) * np.sqrt(252.0))
            return round(float(omega), 5), round(float(alpha), 4), round(float(beta), 4), round(ann_vol, 2)

    ann_fallback = float(np.std(returns[-20:]) * np.sqrt(252.0) * 100.0)
    return 0.05, 0.08, 0.87, round(max(5.0, ann_fallback), 2)


def compute_ewma_vol_series(log_rets: pd.Series, lam: float = 0.94) -> pd.Series:
    """Strictly causal RiskMetrics EWMA annualized volatility (%)."""
    alpha = 1.0 - lam
    ewma_var = (log_rets ** 2).ewm(alpha=alpha, adjust=False).mean()
    return np.sqrt(ewma_var.clip(lower=1e-10)) * np.sqrt(252.0) * 100.0


def forecast_volatility(ohlcv_df: pd.DataFrame) -> Dict[str, object]:
    """Produce GARCH(1,1), EWMA, Realized, Parkinson & ATR forecasts + predicted price bands."""
    ind = compute_indicators(ohlcv_df)
    if ind.empty or len(ind) < 40:
        raise ValueError("Insufficient history for volatility forecasting.")

    close = ind["close"].astype(float)
    high = ind["high"].astype(float)
    low = ind["low"].astype(float)
    log_rets = np.log(close / close.shift(1)).dropna()

    rv_5 = float(log_rets.tail(5).std() * np.sqrt(252.0) * 100.0)
    rv_20 = float(log_rets.tail(20).std() * np.sqrt(252.0) * 100.0)
    rv_60 = float(log_rets.tail(60).std() * np.sqrt(252.0) * 100.0)

    # Parkinson range-based volatility (20-bar)
    hl_log_sq = (np.log(high / low.replace(0.0, np.nan)) ** 2).tail(20).dropna()
    parkinson_20 = float(np.sqrt(hl_log_sq.mean() / (4.0 * np.log(2.0))) * np.sqrt(252.0) * 100.0)

    ewma_series = compute_ewma_vol_series(log_rets)
    ewma_vol = float(ewma_series.iloc[-1])

    omega, alpha, beta, garch_1d_vol = fit_garch_11(log_rets.values)

    # Multi-step GARCH variance projection (mean-reverting toward unconditional variance)
    uncond_var = omega / max(1.0 - alpha - beta, 0.01)
    h_1 = (garch_1d_vol / np.sqrt(252.0)) ** 2
    persistence = alpha + beta
    h_5 = uncond_var + (persistence ** 4) * (h_1 - uncond_var)
    h_10 = uncond_var + (persistence ** 9) * (h_1 - uncond_var)
    garch_5d_vol = float(np.sqrt(max(h_5, 1e-6)) * np.sqrt(252.0))
    garch_10d_vol = float(np.sqrt(max(h_10, 1e-6)) * np.sqrt(252.0))

    last_close = float(close.iloc[-1])
    atr_14 = float(ind["atr_14"].iloc[-1]) if pd.notna(ind["atr_14"].iloc[-1]) else last_close * 0.015
    # Volatility-scaled ATR forecast
    atr_forecast = round(atr_14 * float(np.clip(garch_1d_vol / max(rv_20, 5.0), 0.75, 1.35)), 2)

    # Regime classification
    if garch_1d_vol >= 40.0:
        vol_regime = "EXTREME_VOLATILITY"
    elif garch_1d_vol >= 28.0:
        vol_regime = "HIGH_VOLATILITY"
    elif garch_1d_vol <= 15.0:
        vol_regime = "LOW_VOLATILITY"
    else:
        vol_regime = "NORMAL_VOLATILITY"

    # Expected price range bands (1-sigma & 90% ~ 1.645-sigma)
    ranges: List[dict] = []
    for label, days, ann_vol in [("1d", 1, garch_1d_vol), ("5d", 5, garch_5d_vol), ("10d", 10, garch_10d_vol)]:
        sigma_h = (ann_vol / 100.0) * np.sqrt(days / 252.0)
        ranges.append(
            {
                "horizon": label,
                "forecast_ann_vol_pct": round(ann_vol, 2),
                "expected_move_1sigma_pct": round(sigma_h * 100.0, 2),
                "band_1sigma": [round(last_close * (1.0 - sigma_h), 2), round(last_close * (1.0 + sigma_h), 2)],
                "band_90pct": [
                    round(last_close * (1.0 - 1.645 * sigma_h), 2),
                    round(last_close * (1.0 + 1.645 * sigma_h), 2),
                ],
            }
        )

    # Volatility history series for charts
    rv_20_series = (log_rets.rolling(20).std() * np.sqrt(252.0) * 100.0).dropna()
    common_idx = rv_20_series.index.intersection(ewma_series.index)[-90:]
    history = [
        {
            "timestamp": ind.loc[idx, "timestamp"].isoformat() if hasattr(ind.loc[idx, "timestamp"], "isoformat") else str(ind.loc[idx, "timestamp"]),
            "realized_vol_20": round(float(rv_20_series.loc[idx]), 2),
            "ewma_vol": round(float(ewma_series.loc[idx]), 2),
        }
        for idx in common_idx
    ]

    return {
        "reference_price": round(last_close, 2),
        "volatility_regime": vol_regime,
        "realized_vol_5d_pct": round(rv_5, 2),
        "realized_vol_20d_pct": round(rv_20, 2),
        "realized_vol_60d_pct": round(rv_60, 2),
        "parkinson_vol_20d_pct": round(parkinson_20, 2),
        "ewma_vol_pct": round(ewma_vol, 2),
        "garch_params": {"omega": omega, "alpha": alpha, "beta": beta, "persistence": round(alpha + beta, 4)},
        "garch_forecast_1d_pct": round(garch_1d_vol, 2),
        "garch_forecast_5d_pct": round(garch_5d_vol, 2),
        "garch_forecast_10d_pct": round(garch_10d_vol, 2),
        "atr_14": round(atr_14, 2),
        "atr_forecast": atr_forecast,
        "predicted_ranges": ranges,
        "history": history,
    }
