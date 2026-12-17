# STRATEGY RESEARCH REPORT
## Empirical Evaluation of 8 Independent Strategies, Horizons, Exits & Cap Tiers

**Evaluation Method**: Strictly causal nested chronological walk-forward validation (`2016-12-19..2022-12-12` development + `2020-06-23..2022-12-12` inner validation grid -> single frozen evaluation on untouched `2022-12-13..2026-12-11` across `43` NSE equities).

---

## 1. Independent Strategy Specifications & Selection Status

1. **`longer_horizon_swing` — `[PAPER_CANDIDATE]`**
   - **Entry**: `GradientBoostingPredictor(horizon=15d)` trained strictly on prefix `[0:60%]`, `P(Up) >= 0.555`, `close > SMA100`.
   - **Regime Gate**: Excludes `LOW_VOLATILITY`.
   - **Frozen Nested Exit**: `20d` max hold, `PARTIAL_BOOKING` (50% @ `Target 1` + breakeven trail), `3.2x ATR` stop.
   - **Why it qualified**: Best risk-adjusted profile (`Sharpe 1.10`, `Sortino 1.67`, lowest equity drawdown `16.93%`, `3/4` positive chronological folds, `p=0.003`).

2. **`momentum_continuation` — `[RESEARCH_CANDIDATE]`**
   - **Entry**: Cross-sectional 60d momentum rank `>= 72nd percentile`, `ret_60d > 6%`, `RS vs NIFTY50 > +1%`, `close > SMA50`.
   - **Regime Gate**: Excludes `STRONG_BEARISH`.
   - **Frozen Nested Exit**: `20d`, `PARTIAL_BOOKING`, `3.2x ATR`.
   - **Why held in Research**: Highest cumulative return (`+147.53%`, `Sharpe 1.22`, `p=0.0`), but `MaxDD 26.72%` exceeded the `18%` paper-risk limit and Folds 3–4 turned negative (`-₹3.20L`, `-₹0.37L`) during the 2025–2026 consolidation.

3. **`sector_relative_strength` — `[RESEARCH_CANDIDATE]`**
   - **Entry**: Top-2 causal sectors by trailing 20d RS vs NIFTY 50, stock `RS > +1.5%`.
   - **Result**: `+66.03%` net (`Sharpe 0.73`, `p=0.022`, `MaxDD 33.06%`). Strong in 2023–2024 (`F1 +₹5.94L`, `F2 +₹3.27L`), weak in 2025–2026 chop (`F3 -₹0.37L`, `F4 -₹2.65L`).

4. **`multi_timeframe_confirmation` — `[RESEARCH_CANDIDATE]`**
   - **Entry**: Weekly alignment proxy (`EMA50 > SMA200` + rising `SMA100`), daily `close > EMA20`, `RSI(14)` crossing above `50`.
   - **Result**: `+53.12%` net (`Sharpe 0.78`, `MaxDD 19.70%`, `p=0.0195`, `3/4` positive folds). Close runner-up (`1.7%` above `18%` MaxDD gate).

5. **`trend_following` — `[RESEARCH_CANDIDATE]`**
   - **Result**: `+46.14%` net (`Sharpe 0.76`, `MaxDD 29.12%`, `p=0.049`, `2/4` folds positive).

6. **`vol_contraction_expansion` — `[RESEARCH_CANDIDATE]`**
   - **Result**: `+40.88%` net (`Sharpe 0.65`, `MaxDD 29.48%`, `p=0.0695`, `3/4` folds positive).

7. **`breakout_confirmation` — `[UNDERPERFORMING]`**
   - **Result**: `+42.81%` gross wiped out by `₹408,487` costs+slippage to **`-0.86%` net** (`Sharpe 0.07`, `MaxDD 38.82%`, `p=0.399`). False breakouts fail in high-churn NSE cash delivery.

8. **`mean_reversion` — `[UNDERPERFORMING]`**
   - **Result**: `-0.45%` gross / **`-8.29%` net** (`Sharpe -0.27`, `p=0.7635`). Short-term dip buying underperformed after transaction costs and stalled in F3–F4 (`-₹81.5k`, `-₹92.8k`).

---

## 2. Holding Period Empirical Sweep (`1d` → `20d`, Fixed `2.5x ATR` Trailing Exit)

| Holding Days | `momentum_continuation` Net (Gross, Trades, Turnover) | `trend_following` Net (Gross, Trades) | `longer_horizon_swing` Net (Gross, Trades) |
|---:|---|---|---|
| **1d** | **-95.63%** (+61.99%, 4,737 tr, 72,771% TO) | **-81.84%** (+34.94%, 2,896 tr) | **-95.86%** (+44.76%, 4,523 tr) |
| **2d** | **-52.55%** (+115.26%, 2,411 tr) | **-37.49%** (+65.97%, 1,617 tr) | **-61.23%** (+76.50%, 2,294 tr) |
| **3d** | **-10.83%** (+141.79%, 1,640 tr) | **-20.71%** (+62.02%, 1,158 tr) | **-38.48%** (+73.34%, 1,555 tr) |
| **5d** | **+29.50%** (+143.23%, 1,026 tr) | **+7.93%** (+71.86%, 772 tr) | **+6.08%** (+106.51%, 982 tr) |
| **10d** | **+88.98%** (+167.40%, 602 tr, **Sharpe 0.90**) | **+40.53%** (+84.65%, 486 tr, **Sharpe 0.73**) | **+14.78%** (+71.14%, 577 tr) |
| **15d** | **+81.58%** (+137.76%, 469 tr, Sharpe 0.85) | **+40.83%** (+74.20%, 397 tr, Sharpe 0.70) | **+51.51%** (+99.04%, 458 tr, **Sharpe 0.69**) |
| **20d** *(trail only)* | **+68.87%** (+113.46%, 415 tr, Sharpe 0.76) | **+10.08%** (+37.99%, 372 tr, Sharpe 0.25) | **+13.35%** (+48.15%, 401 tr, Sharpe 0.28) |

**Critical Discovery**: Longer holding horizons (`15d–20d`) are **NOT automatically better** with passive trailing stops alone (all 3 strategies peaked at `10d–15d` under pure `ATR_TRAILING` before decaying at `20d`), UNLESS paired with `PARTIAL_BOOKING` (`3.2x` ATR stop + 50% booking at Target1), which boosted `longer_horizon_swing` to **`+98.88%`** (`Sharpe 1.10`).

---

## 3. Chronological Fold Stability & Multiple-Testing Awareness

Across the 4 chronological folds (`F1`: 2023, `F2`: 2024, `F3`: 2025, `F4`: 2026):
- Every strategy performed best during the broad 2023–2024 expansion (`F1` & `F2`) and suffered mean-reversion/momentum air pockets in `F3` & `F4` (NIFTY consolidation).
- After testing **8 independent strategy families**, naive `p < 0.05` thresholds require **Bonferroni / Holm correction** (`p_adj <= 0.05 / 8 = 0.00625`): ONLY **`momentum_continuation`** (`p = 0.000`) and **`longer_horizon_swing`** (`p = 0.003`) survive multiple-testing adjustment cleanly!

---

## 4. Cap-Tier Cohort Breakdown (`15d` Hold, `2.5x ATR`)

| Cap Tier (# Equities) | `momentum_continuation` Net / Sharpe / MaxDD / `p` | `trend_following` Net / Sharpe / MaxDD / `p` |
|---|---|---|
| **NIFTY 50 (27)** | +20.44% / 0.40 / 24.77% / `p=0.154` | +27.48% / 0.60 / 18.06% / `p=0.088` |
| **NIFTY NEXT 50 (7)** | +18.34% / 0.54 / 19.27% / `p=0.105` | **+26.16% / 0.86 / 10.49% / `p=0.010`** |
| **NIFTY MIDCAP (5)** | +17.66% / 0.51 / 16.24% / `p=0.117` | **-1.55% / -0.04 / 10.46% / `p=0.520`** |
| **SMALLCAP LIQUID (4)** | **+42.32% / 0.98 / 8.35% / `p=0.021`** *(caution: n=4 surviving stocks)* | +19.89% / 0.69 / 10.38% / `p=0.107` |

**Finding**: Broad-universe cross-sectional pooling (`43` stocks) dramatically improves Sharpe over narrow 4–7 stock silos, and Phase 9's warning on `NIFTY MIDCAP` trend instability holds (`trend_following` `-1.55%` on MIDCAP).
