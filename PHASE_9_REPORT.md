# AegisQuant AI — Phase 9 Quantitative Audit & Empirical Validation Report

**Audit Date**: 2026-12-15 (IST)  
**Database**: PostgreSQL 16.15 (`localhost:5433/trade_db`), Alembic Head `7c36ce65bc4f`  
**Evaluation Basis**: Chronological expanding-window walk-forward validation on **100% genuine** Yahoo Finance NSE/BSE market data (`0` synthetic demo candles in PostgreSQL).

---

## 1. Implementation Summary

Phase 9 upgraded AegisQuant AI across 10 quantitative research & infrastructure modules while preserving all Phase 1–8 functionality:
1. **Market Regime Detection** (`app/quant/regime.py`): 3-state causal Gaussian HMM (`CausalGaussianHMM`, forward-only filtering), volatility clustering ratio, ADX, ATR%, MA structure, and NSE market breadth (`STRONG_BULLISH`, `STRONG_BEARISH`, `SIDEWAYS`; `HIGH/LOW/NORMAL_VOLATILITY`; `TRENDING`/`MEAN_REVERTING`).
2. **Sector Intelligence** (`app/quant/sector.py`): 9-sector relative strength vs `NIFTY50`, 5d/20d/60d momentum, volatility, breadth, leaders/laggards, and rotation quadrants (`Banking`, `IT`, `Pharma`, `Automobile`, `Energy`, `FMCG`, `Metals`, `Infrastructure`, `Realty`).
3. **Advanced Feature Engineering** (`app/indicators/features.py`): Expanded from 29 (`FEATURE_COLUMNS`) to **51 causal features** (`ADVANCED_FEATURE_COLUMNS`).
4. **Volatility Forecasting** (`app/quant/volatility.py`, `app/risk/engine.py`): MLE `GARCH(1,1)`, RiskMetrics EWMA (`lambda=0.94`), Realized & Parkinson vol, ATR forecasting, and GARCH-scaled stop-loss sizing.
5. **News & Event Intelligence** (`app/news/service.py`): Live Economic Times RSS ingestion, event classification (`EARNINGS`, `CORPORATE_ACTION`, `REGULATORY`, `ORDER_WIN`, `MACRO`), and point-in-time filtering (`published_at <= as_of`).
6. **Options & Derivatives Gate** (`app/quant/options.py`): Strictly disabled (`DISABLED_NO_AUTHORIZED_FEED`) without an authorized feed; zero fabricated OI/PCR/IV.
7. **Dynamic Regime-Aware Ensemble** (`app/ml/dynamic_ensemble.py`): Regime-specific validation weighting, automatic model disabling below validation floors, and `NO_TRADE` gating.
8. **Utility-Based Trade Selection** (`app/quant/trade_selection.py`): Post-cost risk-adjusted expected utility ranking.
9. **Experiment Tracking** (`app/quant/experiments.py`, `ExperimentRun` ORM): Persists dataset/feature/model versions, split periods, cost assumptions, and Phase 8 deltas.
10. **Quant Lab Frontend** (`frontend/src/app/quant/page.tsx`): Interactive terminal panels for Regimes, Sector Rotation, GARCH Volatility & Options, Utility Ranking, and Experiments.

---

## 2. Migration & Ingestion Status

- **Schema & Migrations**: `alembic current` verified at `7c36ce65bc4f (head)`. Tested full rollback/re-apply (`alembic downgrade -1` → `15c0cc0fe348` → `alembic upgrade head` → `7c36ce65bc4f`) with zero errors. All **22 PostgreSQL tables** (21 domain tables + `alembic_version`) verified intact.
- **Data Integrity**: `SELECT COUNT(*) FROM historical_candles WHERE data_source = 'demo_nse_fixture'` = **0**. Total genuine candles stored = **33,833**.
- **News Ingestion**: `25` articles in DB (`16` live Economic Times RSS articles labeled `RSS`, `feed_errors=0`; `9` labeled `DEMO` retained cleanly separated from live feeds).
- **Missing / Failed / Stale / Unsupported Data Notes**:
  - `TATAMOTORS.NS` returned HTTP 404 on Yahoo Finance due to the Tata Motors demerger; remapped to `TMPV.NS` in `EQUITY_ALIAS_MAP`. Its historical `1d` series holds `486` candles, while its latest snapshot in DB remains `UNAVAILABLE` pending refresh under `TMPV`.
  - `RELIANCE.BO` (BSE) returned only `20` daily candles from Yahoo Finance (upstream `.BO` history truncation vs `807` on `.NS`).
  - As of `2026-12-15 01:28 IST`, the latest settled NSE daily candle on Yahoo was `2026-12-11` (`>96h` from `00:00 IST`), triggering `DataFreshness.STALE` on daily snapshots.
  - Intraday Yahoo limits: `15m` capped at ~55 days (`925` bars on `RELIANCE` & `NIFTY50`); `1h` capped at ~700 days (`1,706`–`1,708` bars); `1m` capped at 7 days.
  - Options chain data is `UNAVAILABLE` (no authorized NSE options feed connected).

---

## 3. Dataset Inventory (PostgreSQL `trade_db`)

| Group | Instruments | Timeframes & Counts | Date Range (`1d`) | Source & Status |
|---|---|---|---|---|
| **NSE Benchmarks & Sectors (9 Indices)** | `NIFTY50`, `NIFTYBANK`, `NIFTYNEXT50`, `NIFTYIT`, `NIFTYPHARMA`, `NIFTYMIDCAP100`, `NIFTYAUTO`, `NIFTYFMCG`, `NIFTYMETAL` | `1d`: `504–806` bars (`27–31` missing slots in 2023–24 due to pre-2025 holiday gaps); `NIFTY50` also `1h=1,708`, `15m=925` | `2023-09-04` to `2026-12-11` (`504`-bar sector indices from `2024-11-25`) | `yahoo_finance_delayed` (`STALE` >96h) |
| **BSE Index & Equity (2)** | `SENSEX`, `RELIANCE (BSE)` | `SENSEX`: `804` (`1d`); `RELIANCE.BO`: `20` (`1d`) | `2023-09-04` to `2026-12-11` | `yahoo_finance_delayed` (`.BO` truncated) |
| **NSE Large-Cap Core (25)** | `RELIANCE`, `TCS`, `HDFCBANK`, `INFY`, `ICICIBANK`, `SBIN`, `BHARTIARTL`, `ITC`, `LT`, `SUNPHARMA`, `AXISBANK`, `KOTAKBANK`, `HINDUNILVR`, `BAJFINANCE`, `TATASTEEL`, `ONGC`, `NTPC`, `ADANIPORTS`, `MARUTI`, `M&M`, `CIPLA`, `DRREDDY`, `JSWSTEEL`, `HINDALCO`, `TATAMOTORS` | Original core: `807` (`1d`, `RELIANCE` also `1h=1,706`, `15m=925`); Phase 9 additions: `508` (`1d`); `TATAMOTORS`: `486` (`1d`) | `2023-09-04` to `2026-12-11` (`2024-11-25` for 508-bar additions) | `yahoo_finance_delayed` (`TATAMOTORS` snapshot `UNAVAILABLE`) |
| **NSE Mid-Cap & Next-50 (6)** | `PERSISTENT`, `DIXON`, `HAL`, `TRENT`, `DLF`, `GODREJPROP` | `508–807` (`1d`) | `2023-09-04` to `2026-12-11` | `yahoo_finance_delayed` (`STALE` >96h) |

---

## 4. Phase 8 vs Phase 9 Quantitative Comparison (26 Chronological OOS Runs)

Evaluated chronologically across **13 NSE instruments** (8 large-caps, 4 mid-caps, `NIFTY50`) × **2 horizons** (`1d`, `5d`) = **4,849 OOS observations** (`15 bps/turn` transaction cost):

| Model | Mean Acc | Active Acc | Prec | Recall | F1 | Brier | ECE | MAE | RMSE | Median Net | Mean Net | Mean Sharpe | Mean Sortino | Mean MaxDD | Median PF | Turnover | Trades | NO_TRADE % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Naive Baseline** | 48.59% | N/A | 0.484 | 0.477 | 0.480 | 0.2509 | 0.0484 | 0.02138 | 0.02859 | +0.00% | +0.00% | 0.00 | 0.00 | 0.00% | 0.00 | 0.0 | 0.0 | 0.0% |
| **Hist Drift Baseline** | **50.63%** | 51.25% | 0.426 | 0.846 | 0.566 | **0.2515** | **0.0421** | 0.02145 | **0.02845** | **+7.23%** | **+63.35%** | **0.91** | **1.74** | 34.84% | **1.10** | 0.8 | 0.8 | 0.0% |
| **XGBoost (P8 29f)** | 50.59% | 50.63% | 0.504 | 0.625 | 0.548 | 0.2994 | 0.1970 | 0.02488 | 0.03223 | -3.62% | +8.73% | -0.06 | 0.13 | 42.62% | 0.99 | 85.7 | 53.0 | 0.0% |
| **LSTM (P8 29f)** | 48.13% | 49.14% | 0.485 | 0.664 | 0.548 | 0.2935 | 0.1869 | 0.02924 | 0.03713 | -2.65% | +18.34% | 0.21 | 0.60 | 40.07% | 1.04 | 21.2 | 18.4 | 0.0% |
| **Phase 8 Static Ens** | 50.40% | 50.42% | **0.530** | 0.512 | 0.456 | 0.2546 | 0.0710 | 0.02385 | 0.03111 | -3.48% | +1.47% | -0.09 | 0.11 | 37.68% | 1.02 | 37.2 | 35.4 | 0.0% |
| **Phase 9 Dynamic Ens** | 49.91% | **52.53%** | 0.501 | **0.943** | **0.646** | **0.2519** | **0.0456** | **0.02251** | **0.02980** | +0.00% | +6.32% | 0.26 | 0.71 | **14.42%** | 0.98 | 13.5 | 13.1 | 77.8% |

**Key Observations**:
- **Phase 9 vs Phase 8**: Phase 9 improved active directional accuracy (`52.53%` vs `50.42%`), cut calibration error (`ECE 0.0456` vs `0.0710`), flipped mean Sharpe positive (`+0.26` vs `-0.09`), increased Sortino (`+0.71` vs `+0.11`), and reduced **mean maximum drawdown by 61.7%** (`14.42%` vs `37.68%`) while cutting turnover by `63.7%`.
- **Benchmark Reality Check**: Over this bullish 2025–2026 Indian equity test window, the simple **Historical Drift Baseline** (passive positive drift) achieved `+63.35%` mean (`+7.23%` median, Sharpe `0.91`) with `34.84%` max drawdown—outperforming every active ML model on cumulative return.

---

## 5. Model & Feature Ablation Study (16 Runs: 8 Stocks × 1d/5d)

| Ablation Variant | Mean Acc | Mean Brier | Mean ECE | Median Net | Mean Net | Mean Sharpe | Mean MaxDD | NO_TRADE % | Component Verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **Full Phase 9** | 49.57% | **0.2509** | **0.0433** | 0.00% | **+3.15%** | **+0.08** | **10.89%** | 86.9% | Reference |
| **- Market Regime Features** | 49.70% | 0.2522 | 0.0504 | 0.00% | +1.52% | +0.05 | 16.73% | 79.6% | **KEEP** (improves Brier, ECE & cuts MaxDD by 5.84%) |
| **- Sector Relative Strength** | 49.03% | 0.2544 | 0.0509 | 0.00% | -4.54% | -0.20 | 15.50% | 80.8% | **KEEP** (strongest feature contributor to net return & Sharpe) |
| **- EWMA & Vol Clustering** | 49.66% | 0.2512 | 0.0432 | 0.00% | +2.19% | -0.07 | 13.19% | 83.2% | **KEEP** (improves Sharpe from -0.07 to +0.08 & lowers MaxDD) |
| **- Dynamic Regime Weighting** | 49.02% | 0.2959 | 0.1946 | -8.11% | -13.40% | -0.49 | 43.60% | 7.7% | **ESSENTIAL** (removing it quadruples ECE & MaxDD) |
| **- Utility NO_TRADE Gate** | 51.68% | 0.2504 | 0.0416 | -13.34% | +13.13% | +0.12 | 27.60% | 36.6% | **KEEP WITH TUNING** (eliminates -13.34% median churn loss & cuts MaxDD from 27.6% to 10.9%) |
| **+ Point-in-Time News Overlay** | 49.57% | 0.2509 | 0.0433 | 0.00% | +3.15% | +0.08 | 10.89% | 86.9% | **DISABLE FOR BACKTEST / CONTEXT ONLY** (zero pre-Dec-2026 archive) |
| **GARCH(1,1) ATR Stop Scaling** | — | — | — | — | — | — | — | — | **KEEP FOR RISK** (adapts stop distance from 3.32% on low-vol `ICICIBANK` to 10.37% on high-vol `DIXON` vs 5.36% fixed avg) |
| **Options-Derived Features** | — | — | — | — | — | — | — | — | **DISABLED** (no authorized NSE option-chain feed) |

---

## 6. Regime-Wise, Cap-Tier & `NO_TRADE` Counterfactual Validation

### By Market Regime (with 95% Wilson Binomial CI)
| Cohort / Regime | OOS `n` | P8 Acc (95% CI) | P9 Acc (95% CI) | Accepted `n` | Accepted Hit % | Accepted Mean Net (bps) | Rejected `n` | Rejected Counterfactual Hit % | Rejected Counterfactual Net (bps) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **OVERALL** | **4,849** | 50.40% (49.0–51.8%) | 49.91% (48.5–51.3%) | **1,075** | **50.88%** | **+3.60 bps** | **3,774** | 51.25% | **-3.48 bps** |
| **SIDEWAYS** | 2,054 | 50.63% (48.5–52.8%) | **53.46%** (51.3–55.6%) | 387 | 50.90% | **+21.84 bps** | 1,667 | 50.57% | -1.83 bps |
| **STRONG_BEARISH** | 1,495 | 51.97% (49.4–54.5%) | 48.29% (45.8–50.8%) | 353 | **52.97%** | **+14.13 bps** | 1,142 | 50.70% | -3.46 bps |
| **STRONG_BULLISH** | 1,300 | 48.23% (45.5–51.0%) | 46.15% (43.5–48.9%) | 335 | 48.66% | **-28.56 bps** | 965 | 53.06% | -6.34 bps |
| **NORMAL_VOLATILITY** | 3,653 | 50.29% (48.7–51.9%) | **51.16%** (49.5–52.8%) | 799 | **53.19%** | **+15.70 bps** | 2,854 | 50.67% | -8.13 bps |
| **HIGH_VOLATILITY** | 598 | 47.66% (43.7–51.7%) | **56.69%** (52.7–60.6%) | 150 | 49.33% | **+16.91 bps** | 448 | 51.12% | +13.49 bps |
| **LOW_VOLATILITY** | 598 | 53.85% (49.8–57.8%) | **35.45%** (31.7–39.4%) | 126 | **38.10%** | **-88.96 bps** | 472 | 54.87% | **+8.55 bps** |
| **INDEX (`NIFTY50`)** | 373 | 53.35% (48.3–58.4%) | 48.79% (43.8–53.9%) | 185 | **51.35%** | **+29.03 bps** | 188 | 47.87% | -37.30 bps |
| **LARGE-CAP (8 stocks)** | 2,984 | 50.67% (48.9–52.5%) | 49.40% (47.6–51.2%) | 545 | **51.74%** | **+14.76 bps** | 2,439 | 51.87% | -3.22 bps |
| **MID-CAP (4 stocks)** | 1,492 | 49.13% (46.6–51.7%) | 51.21% (48.7–53.7%) | 345 | 49.28% | **-27.66 bps** | 1,147 | 50.48% | +1.52 bps |

**`NO_TRADE` Validation Conclusion**:
- Overall, `NO_TRADE` rejected **77.8%** of observations (`3,774 / 4,849`). Rejected bars had negative counterfactual net return (**`-3.48 bps`**), whereas accepted trades earned **`+3.60 bps`** (`+21.84 bps` in `SIDEWAYS`, `+15.70 bps` in `NORMAL_VOLATILITY`, `+29.03 bps` on `NIFTY50`, `+14.76 bps` on Large-Caps).
- **Failure Mode Identified**: In `LOW_VOLATILITY` (`-88.96 bps`), `STRONG_BULLISH` (`-28.56 bps`), and `MID`-cap stocks (`-27.66 bps`), active ML trades lost money against positive counterfactual drift.

---

## 7. Sector-Wise Results (`1d` + `5d` Combined)

| Sector | Runs | P8 Acc | P9 Acc | P8 Brier | P9 Brier | P8 Mean Net | P9 Mean Net | P8 Mean MaxDD | P9 Mean MaxDD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Banking** | 4 | 50.4% | 51.1% | 0.2509 | **0.2499** | +32.2% | +7.9% | 33.2% | **0.9%** |
| **IT** | 6 | 51.6% | 48.8% | 0.2525 | **0.2512** | -7.7% | **-6.4%** | 40.9% | **12.5%** |
| **Pharma** | 2 | 45.3% | **50.7%** | 0.2652 | **0.2509** | -19.0% | **+44.4%** | 39.4% | **23.4%** |
| **FMCG** | 2 | 50.9% | **52.0%** | 0.2569 | **0.2494** | -18.8% | **+2.2%** | 39.0% | **2.9%** |
| **Infrastructure** | 2 | 50.1% | 49.6% | 0.2529 | 0.2542 | +12.6% | **+20.8%** | 29.2% | **28.0%** |
| **Retail** | 2 | 49.1% | **51.2%** | 0.2631 | **0.2508** | -30.7% | **+4.5%** | 52.4% | **18.5%** |
| **Defence** | 2 | 48.8% | **51.5%** | 0.2571 | **0.2510** | -37.2% | **-14.4%** | 48.6% | **20.6%** |
| **Energy** | 2 | 51.5% | 47.7% | 0.2506 | **0.2505** | +16.0% | -10.1% | 30.3% | **10.0%** |
| **Consumer Durables** | 2 | 50.7% | 48.8% | 0.2525 | 0.2623 | +4.3% | -15.0% | 41.5% | **27.5%** |
| **Index (`NIFTY50`)** | 2 | 53.3% | 48.8% | 0.2518 | 0.2521 | +50.6% | **+53.3%** | 20.3% | **17.5%** |

---

## 8. Risk & Drawdown Analysis

- Across all 26 runs, Phase 9 cut **mean max drawdown from 37.68% (Phase 8) to 14.42%** (and from `42.62%` raw XGBoost).
- Banking max drawdown fell from `33.2%` to `0.9%`; FMCG from `39.0%` to `2.9%`; IT from `40.9%` to `12.5%`.
- `GARCH(1,1)` stop-loss adaptation dynamically scaled stop distances between `3.32%` (`ICICIBANK`) and `10.37%` (`DIXON`), aligning risk budget with forward conditional variance.

---

## 9. Data Leakage & Integrity Audit

| Audit Item | Finding | Status |
|---|---|---|
| **Feature timestamps & rolling windows** | All 51 features use `.rolling()`, `.ewm()`, `.shift(k >= 0)` strictly causal. Verified via prefix-truncation invariance tests (`< 1e-6`). | **PASS** |
| **Regime scaler fitting (Fixed in Audit)** | `detect_market_regimes()` previously normalized `vol_20` using full-series `.median()`/`.std()` and filled early `vol_5` using full `ret_1.std()`. **Fixed** in `regime.py` to fit strictly on `[:fit_end]` (`55%` prefix). | **FIXED & PASS** |
| **News publication timestamps** | `get_point_in_time_sentiment()` filters `published_at <= as_of`; verified by future-news exclusion unit test. | **PASS** |
| **Corporate action adjustments** | Yahoo `auto_adjust=True` + `apply_corporate_action_adjustment()` verified. | **PASS** |
| **Model training cutoff & scalers** | LSTM/Transformer standardize strictly on `X_train`; Ensemble Logistic calibrator fits strictly on `X_val`. | **PASS** |
| **Target construction** | `shift(-horizon_bars)` drops unmatured tail rows (`len(inf) - len(train) == horizon_bars`). | **PASS** |
| **Options expiry & timestamp** | Module returns `DISABLED_NO_AUTHORIZED_FEED` when no authorized feed exists. | **PASS** |
| **Universe survivorship bias** | **Identified Limitation**: Universe uses 2026 active NIFTY/Midcap survivors (lacks historical delisted/demoted constituents). | **DOCUMENTED** |

---

## 10. Production Reliability Findings

- **API Auth & Validation**: Unauthenticated requests to `/portfolio`, `/paper-trading/orders`, `/risk/analytics`, and `/settings/risk` return `401 Unauthorized`; invalid symbols return `404`; invalid timeframes return `400`; empty DataFrames are guarded cleanly.
- **No Silent Demo Fallback**: Failing real providers return `DataFreshness.UNAVAILABLE` (verified via monkeypatch failure test).
- **Database Rollback**: `alembic downgrade -1` and `alembic upgrade head` verified cleanly on PostgreSQL 16.
- **UI States**: Verified production `next build` across all 17 routes including `/quant` and `/accuracy`.

---

## 11. Key Limitations

1. **Historical Window Depth (2–3 Years)**: Only `508–807` daily candles per symbol; too short to train deep neural architectures or saturate 3-regime conditional validation folds.
2. **Survivorship Bias**: Universe reflects current 2026 NSE constituents.
3. **Lack of Institutional Flow & Derivatives Data**: No FII/DII daily cash/derivatives flows, no India VIX series, and no authorized options chain feed.
4. **Bull-Market Benchmark Dominance**: Passive historical drift (`+63.35%` mean, Sharpe `0.91`) dominated active trading in this bullish 2025–2026 sample.

---

## 12. Go / No-Go Recommendation

**RECOMMENDATION: NO-GO for Real-Money Automated Trading; GO for Paper Trading & Research Terminal Deployment.**
- Phase 9 achieved major engineering and risk wins: well-calibrated probabilities (`ECE = 0.0456`), `-61.7%` drawdown reduction (`14.42%` vs `37.68%`), positive `NO_TRADE` selectivity on Large-Caps (`+14.76 bps`) and `NIFTY50` (`+29.03 bps`), and verified leakage/reliability controls.
- However, negative performance in `LOW_VOLATILITY` (`-88.96 bps`), `STRONG_BULLISH` (`-28.56 bps`), and `MID`-cap (`-27.66 bps`) regimes, combined with passive benchmark dominance (`+63.35%`), means live real-money deployment is **not statistically justified**.
