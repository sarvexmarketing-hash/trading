"""Module 1: Causal Market Regime Detection Engine (Gaussian HMM + Breadth + Volatility Clustering + ADX/MA Structure)."""

from typing import Dict, List, Optional
import numpy as np
import pandas as pd

from app.indicators.engine import compute_indicators


class CausalGaussianHMM:
    """Lightweight 3-state diagonal-covariance Gaussian HMM with strictly causal forward filtering.

    States represent market environments ordered by mean return:
    0 = BEAR_HIGH_VOL, 1 = SIDEWAYS_RANGE, 2 = BULL_LOW_VOL
    """

    def __init__(self, n_states: int = 3, n_iter: int = 18, seed: int = 42) -> None:
        self.n_states = n_states
        self.n_iter = n_iter
        self.seed = seed
        self.pi: np.ndarray | None = None
        self.A: np.ndarray | None = None
        self.means: np.ndarray | None = None
        self.vars: np.ndarray | None = None
        self.order_: np.ndarray | None = None

    def _gaussian_pdf(self, X: np.ndarray) -> np.ndarray:
        # X: (T, D)
        T, D = X.shape
        lik = np.zeros((T, self.n_states), dtype=float)
        assert self.means is not None and self.vars is not None
        for k in range(self.n_states):
            var = np.maximum(self.vars[k], 1e-6)
            diff = X - self.means[k]
            log_prob = -0.5 * np.sum(np.log(2.0 * np.pi * var) + (diff ** 2) / var, axis=1)
            lik[:, k] = np.exp(np.clip(log_prob, -50.0, 50.0))
        return np.maximum(lik, 1e-12)

    def fit(self, X: np.ndarray) -> "CausalGaussianHMM":
        """Fit HMM via Baum-Welch EM strictly on historical training observations."""
        T, D = X.shape
        if T < 30:
            raise ValueError("Need >= 30 observations to fit Gaussian HMM.")

        # Quantile initialization along first feature (return)
        q_idx = np.argsort(X[:, 0])
        splits = np.array_split(q_idx, self.n_states)
        self.means = np.array([X[s].mean(axis=0) for s in splits], dtype=float)
        self.vars = np.array([np.maximum(X[s].var(axis=0), 1e-4) for s in splits], dtype=float)
        self.pi = np.full(self.n_states, 1.0 / self.n_states, dtype=float)
        self.A = np.full((self.n_states, self.n_states), 0.05 / max(1, self.n_states - 1), dtype=float)
        np.fill_diagonal(self.A, 0.95)

        for _ in range(self.n_iter):
            B = self._gaussian_pdf(X)
            # Forward pass (scaled)
            alpha = np.zeros((T, self.n_states), dtype=float)
            c = np.zeros(T, dtype=float)
            alpha[0] = self.pi * B[0]
            c[0] = max(alpha[0].sum(), 1e-12)
            alpha[0] /= c[0]
            for t in range(1, T):
                alpha[t] = (alpha[t - 1] @ self.A) * B[t]
                c[t] = max(alpha[t].sum(), 1e-12)
                alpha[t] /= c[t]

            # Backward pass
            beta = np.ones((T, self.n_states), dtype=float)
            for t in range(T - 2, -1, -1):
                beta[t] = (self.A @ (B[t + 1] * beta[t + 1])) / c[t + 1]

            gamma = alpha * beta
            gamma /= np.maximum(gamma.sum(axis=1, keepdims=True), 1e-12)

            xi_sum = np.zeros((self.n_states, self.n_states), dtype=float)
            for t in range(T - 1):
                xi = (alpha[t][:, None] * self.A) * (B[t + 1] * beta[t + 1])[None, :]
                xi_sum += xi / max(xi.sum(), 1e-12)

            self.pi = np.maximum(gamma[0], 1e-4)
            self.pi /= self.pi.sum()
            self.A = np.maximum(xi_sum / np.maximum(gamma[:-1].sum(axis=0)[:, None], 1e-12), 1e-4)
            self.A /= self.A.sum(axis=1, keepdims=True)

            denom = np.maximum(gamma.sum(axis=0)[:, None], 1e-6)
            self.means = (gamma.T @ X) / denom
            for k in range(self.n_states):
                diff = X - self.means[k]
                self.vars[k] = np.maximum((gamma[:, k : k + 1] * (diff ** 2)).sum(axis=0) / denom[k], 1e-4)

        # Canonical state ordering by mean return (0=bearish, 1=sideways, 2=bullish)
        self.order_ = np.argsort(self.means[:, 0])
        return self

    def filter_probabilities(self, X: np.ndarray) -> np.ndarray:
        """Strictly causal forward filtering: P(state_t | X_{0..t}) with zero future backward pass."""
        if self.means is None or self.A is None or self.pi is None or self.order_ is None:
            raise RuntimeError("HMM must be fitted first.")
        T = len(X)
        B = self._gaussian_pdf(X)
        alpha = np.zeros((T, self.n_states), dtype=float)
        alpha[0] = self.pi * B[0]
        alpha[0] /= max(alpha[0].sum(), 1e-12)
        for t in range(1, T):
            alpha[t] = (alpha[t - 1] @ self.A) * B[t]
            alpha[t] /= max(alpha[t].sum(), 1e-12)
        # Reorder columns to [BEAR, SIDEWAYS, BULL]
        return alpha[:, self.order_]


def detect_market_regimes(
    index_df: pd.DataFrame,
    breadth_series: Optional[pd.Series] = None,
) -> pd.DataFrame:
    """Detect historical & current market regimes strictly causally across an index series.

    Outputs columns:
    - primary_regime: STRONG_BULLISH | STRONG_BEARISH | SIDEWAYS
    - volatility_regime: HIGH_VOLATILITY | LOW_VOLATILITY | NORMAL_VOLATILITY
    - structure_regime: TRENDING | MEAN_REVERTING
    - hmm_bear_prob, hmm_sideways_prob, hmm_bull_prob
    - vol_clustering_ratio, adx, atr_pct, market_breadth_pct
    """
    ind = compute_indicators(index_df)
    if ind.empty or len(ind) < 60:
        return pd.DataFrame()

    close = ind["close"].astype(float)
    ret_1 = close.pct_change().fillna(0.0)
    ret_5 = close.pct_change(5).fillna(0.0)
    ret_20 = close.pct_change(20).fillna(0.0)
    vol_5 = (ret_1.rolling(5, min_periods=2).std().fillna(0.01) * np.sqrt(252.0) * 100.0)
    vol_20 = ind["hist_volatility_20"].fillna(vol_5).astype(float)
    vol_cluster = (vol_5 / vol_20.replace(0.0, np.nan)).fillna(1.0).clip(0.3, 3.0)
    adx = ind["trend_strength"].fillna(20.0).astype(float)
    atr_pct = (ind["atr_14"] / close.replace(0.0, np.nan)).fillna(0.01).astype(float) * 100.0

    # Fit causal HMM and vol standardization strictly on initial fit_end prefix (zero future leakage)
    fit_end = max(60, int(len(close) * 0.55))
    vol_med = float(vol_20.iloc[:fit_end].median())
    vol_std = max(float(vol_20.iloc[:fit_end].std()), 1.0)
    obs = np.column_stack(
        [
            ret_5.values,
            (vol_20.values - vol_med) / vol_std,
            (adx.values - 25.0) / 15.0,
        ]
    )
    hmm = CausalGaussianHMM(n_states=3).fit(obs[:fit_end])
    probs = hmm.filter_probabilities(obs)

    out = pd.DataFrame(
        {
            "timestamp": ind["timestamp"],
            "close": close,
            "ret_5_pct": (ret_5 * 100.0).round(2),
            "ret_20_pct": (ret_20 * 100.0).round(2),
            "vol_20_pct": vol_20.round(2),
            "vol_clustering_ratio": vol_cluster.round(3),
            "adx": adx.round(2),
            "atr_pct": atr_pct.round(3),
            "sma_20": ind["sma_20"],
            "sma_50": ind["sma_50"],
            "sma_200": ind["sma_200"],
            "hmm_bear_prob": np.round(probs[:, 0], 4),
            "hmm_sideways_prob": np.round(probs[:, 1], 4),
            "hmm_bull_prob": np.round(probs[:, 2], 4),
        }
    )

    if breadth_series is not None and not breadth_series.empty:
        aligned = out["timestamp"].map(breadth_series.to_dict()).ffill().fillna(50.0)
        out["market_breadth_pct"] = aligned.round(1)
    else:
        out["market_breadth_pct"] = 50.0

    # Causal percentile threshold for high/low volatility using expanding quantile (min 40 bars)
    vol_q75 = vol_20.expanding(min_periods=30).quantile(0.75).fillna(22.0)
    vol_q25 = vol_20.expanding(min_periods=30).quantile(0.25).fillna(12.0)

    primary_regimes: List[str] = []
    vol_regimes: List[str] = []
    struct_regimes: List[str] = []

    for i in range(len(out)):
        c = float(out.iloc[i]["close"])
        s20 = out.iloc[i]["sma_20"]
        s50 = out.iloc[i]["sma_50"]
        r20 = float(out.iloc[i]["ret_20_pct"])
        v20 = float(out.iloc[i]["vol_20_pct"])
        b_prob = float(out.iloc[i]["hmm_bull_prob"])
        bear_prob = float(out.iloc[i]["hmm_bear_prob"])
        adx_val = float(out.iloc[i]["adx"])
        breadth = float(out.iloc[i]["market_breadth_pct"])

        ma_bull = pd.notna(s20) and pd.notna(s50) and (c > s20 > s50)
        ma_bear = pd.notna(s20) and pd.notna(s50) and (c < s20 < s50)

        if (ma_bull and r20 > 1.5 and breadth >= 50.0) or (b_prob > 0.62 and r20 > 0.5):
            primary_regimes.append("STRONG_BULLISH")
        elif (ma_bear and r20 < -1.5 and breadth <= 50.0) or (bear_prob > 0.62 and r20 < -0.5):
            primary_regimes.append("STRONG_BEARISH")
        else:
            primary_regimes.append("SIDEWAYS")

        if v20 >= max(float(vol_q75.iloc[i]), 20.0):
            vol_regimes.append("HIGH_VOLATILITY")
        elif v20 <= min(float(vol_q25.iloc[i]), 13.5):
            vol_regimes.append("LOW_VOLATILITY")
        else:
            vol_regimes.append("NORMAL_VOLATILITY")

        if adx_val >= 23.0 and (ma_bull or ma_bear):
            struct_regimes.append("TRENDING")
        else:
            struct_regimes.append("MEAN_REVERTING")

    out["primary_regime"] = primary_regimes
    out["volatility_regime"] = vol_regimes
    out["structure_regime"] = struct_regimes
    return out


def evaluate_regimes_historically(regime_df: pd.DataFrame, horizon_bars: int = 5) -> Dict[str, object]:
    """Summarize historical forward returns & stability across detected regimes."""
    if regime_df.empty or len(regime_df) < 40:
        return {"current": {}, "historical_evaluation": []}

    df = regime_df.copy()
    df["fwd_ret_pct"] = ((df["close"].shift(-horizon_bars) - df["close"]) / df["close"]) * 100.0
    eval_df = df.dropna(subset=["fwd_ret_pct"])

    hist_rows = []
    for col in ("primary_regime", "volatility_regime", "structure_regime"):
        for reg_val, grp in eval_df.groupby(col):
            hist_rows.append(
                {
                    "dimension": col,
                    "regime": str(reg_val),
                    "bar_count": int(len(grp)),
                    "pct_of_history": round(len(grp) / len(eval_df) * 100.0, 1),
                    "mean_fwd_5d_ret_pct": round(float(grp["fwd_ret_pct"].mean()), 2),
                    "positive_rate_pct": round(float((grp["fwd_ret_pct"] > 0).mean() * 100.0), 1),
                    "avg_vol_20_pct": round(float(grp["vol_20_pct"].mean()), 2),
                }
            )

    last = regime_df.iloc[-1]
    timeline = [
        {
            "timestamp": r["timestamp"].isoformat() if hasattr(r["timestamp"], "isoformat") else str(r["timestamp"]),
            "close": round(float(r["close"]), 2),
            "primary_regime": r["primary_regime"],
            "volatility_regime": r["volatility_regime"],
            "structure_regime": r["structure_regime"],
            "hmm_bull_prob": float(r["hmm_bull_prob"]),
            "hmm_bear_prob": float(r["hmm_bear_prob"]),
            "vol_20_pct": float(r["vol_20_pct"]),
            "market_breadth_pct": float(r["market_breadth_pct"]),
        }
        for _, r in regime_df.tail(90).iterrows()
    ]

    return {
        "current": timeline[-1] if timeline else {},
        "historical_evaluation": hist_rows,
        "timeline": timeline,
    }
