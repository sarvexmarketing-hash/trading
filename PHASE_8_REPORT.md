# AegisQuant AI — Phase 8 Real Market Data & Quantitative Validation Report

**Evaluation Date**: 2026-12-15 (IST)  
**Environment**: FastAPI + PostgreSQL 16 + PyTorch 2.15 + XGBoost 3.4 + LightGBM 4.7 + yfinance 1.8

---

## 1. Market Data Providers Integrated & Audited

| Provider | Class | Data Type | Freshness Tag | Status | Notes |
|---|---|---|---|---|---|
| **Yahoo Finance NSE/BSE** | `YahooDelayedProvider` | Genuine Historical & Delayed Exchange Data | `DELAYED` (or `STALE` if past threshold) | Active | Supports `.NS`, `.BO`, indices (`^NSEI`, `^NSEBANK`, `^BSESN`, `^NSMIDCP`, `^NSEMDCP50`, `^CNXIT`, `^CNXPHARMA`), intraday (`1m`–`1h`), daily (`1d`/`1wk`), and corporate actions (`splits`, `dividends`). |
| **Authorized NSE Bhavcopy CSV** | `NseCsvProvider` | Genuine EOD / Authorized CSV | `DELAYED` / `STALE` | Ready | Local directory ingestion (`./data/bhavcopy`) for licensed/official Bhavcopy exports. |
| **Demo Fixture Provider** | `DemoMarketDataProvider` | Synthetic Seeded Data | `DEMO` | Isolated | Used strictly for offline unit tests and explicit demo mode. **Never silently substituted** when a real provider fails (`UNAVAILABLE` is returned instead). |

### Audit Fixes Implemented in Phase 8
1. **Trailing `NaN` Row Handling**: Observed Yahoo Finance emitting a trailing unsettled date row with `NaN` OHLCV (`2026-12-14` for NSE equities at `01:15 IST` on `2026-12-15`). `YahooDelayedProvider` now filters `NaN`/`Inf`/non-positive rows before candle and snapshot construction.
2. **Corporate Action Symbol Mapping**: `TATAMOTORS.NS` returned HTTP 404 on Yahoo Finance following the Tata Motors demerger; mapped `TATAMOTORS` -> `TMPV.NS` in `EQUITY_ALIAS_MAP` and mapped `NIFTYMIDCAP100` -> `^NSEMDCP50` in `INDEX_TICKER_MAP`.
3. **Timezone-Aware Missing Candle Detection**: Fixed `detect_missing_candles()` in `validator.py` to evaluate trading dates in the exchange local timezone (`Asia/Kolkata`) rather than UTC (`00:00 IST` = `18:30 UTC` previous day), eliminating false-positive weekend gap counts.
4. **No Silent Demo Fallback**: Added `DataFreshness.UNAVAILABLE`. When `yahoo_delayed` fails or returns empty data, API responses and signals report `UNAVAILABLE` and suppress BUY execution signals.

---

## 2. Actual Historical Data Coverage Ingested

Ingested into PostgreSQL 16 (`trade_db`, port `5433`) from `yahoo_finance_delayed`:

- **Total Active Universe**: **28 / 28** instruments populated with non-zero genuine historical candles (`26 NSE`, `2 BSE`).
- **NSE Daily (`1d`) Coverage**:
  - 20 NSE Equities (`RELIANCE`, `TCS`, `HDFCBANK`, `INFY`, `ICICIBANK`, `SBIN`, `BHARTIARTL`, `ITC`, `LT`, `TATAMOTORS`→`TMPV`, `SUNPHARMA`, `AXISBANK`, `KOTAKBANK`, `HINDUNILVR`, `BAJFINANCE`, `TATASTEEL`, `TRENT`, `HAL`, `PERSISTENT`, `DIXON`): **486 daily candles each** (approx. 2 years, `4` missing expected trading-day slots due to 2024 Indian holidays not yet listed in the 2025–2026 holiday calendar).
  - NSE Indices: `NIFTY50` (`485`), `NIFTYBANK` (`484`), `NIFTYNEXT50` (`484`), `NIFTYIT` (`484`), `NIFTYPHARMA` (`483`), `NIFTYMIDCAP100` (`482`).
- **BSE Daily (`1d`) Coverage**:
  - `SENSEX` (`^BSESN`): **484 daily candles**.
  - `RELIANCE.BO`: **20 daily candles** (Yahoo Finance returned a truncated 1-month window for `.BO` equity history in this session).
- **Intraday Coverage (`1h`, `15m`)**:
  - `RELIANCE.NS`: `1,706` hourly bars (`1h`) and `925` 15-minute bars (`15m`).
  - `NIFTY50` (`^NSEI`): `1,708` hourly bars (`1h`) and `925` 15-minute bars (`15m`).

### Data Source Limitations
- **No Real-Time Tick/WebSocket Feed**: Yahoo Finance is a delayed public source (`15m`+ delay intraday; EOD updates vary by symbol).
- **Weekend / Holiday Staleness Trigger**: At `2026-12-15 01:22 IST`, the latest settled NSE daily candle on Yahoo was Friday `2026-12-11` (>96 hours old from `00:00 IST`). Consequently, our strict `96h` staleness threshold flagged snapshots as `STALE` and the Risk Gate suppressed all live BUY signals (`risk_approved = false`, `classification = NEUTRAL`).
- **Intraday Lookback Caps**: Yahoo restricts `15m` history to ~55–60 days and `1m` history to 7 days, limiting deep intraday ML training.
- **Historical Holiday Calendar**: `INDIA_MARKET_HOLIDAYS` covers 2025–2026; 2024 exchange holidays appear as `4–7` missing daily slots in 2-year audits.

---

## 3. Walk-Forward Validation Results (Genuine NSE Historical Data)

Methodology: Expanding-window 3-fold walk-forward validation (`run_walk_forward_validation`), reserving the first 50% of bars for initial training/validation and evaluating strictly chronologically on out-of-sample folds. Net OOS strategy return assumes `15 bps` transaction cost per position change (`+1` if `P(up) > 0.52`, `-1` if `P(up) < 0.48`, `0` otherwise).

### Per-Stock, Timeframe & Horizon Results

| Symbol | TF | Horizon | OOS N | Naive Acc | Hist Acc | XGB Acc | LGBM Acc | LSTM Acc | Transf Acc | Ens Acc | Ens Brier | Ens ECE | Ens Net Ret | Beats Baselines |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| RELIANCE | 1d | 1d | 379 | 46.2% | 48.8% | 53.0% | 53.0% | 50.7% | 49.9% | **53.6%** | 0.2511 | 0.0266 | **+12.19%** | **True** |
| RELIANCE | 1d | 5d | 377 | 48.5% | 49.6% | 50.7% | 49.9% | 52.0% | **57.6%** | 54.4% | 0.2566 | 0.0787 | +18.49% | False |
| RELIANCE | 1d | 10d | 374 | 48.9% | 44.4% | 45.7% | 47.9% | 55.4% | 56.4% | **53.7%** | 0.2577 | 0.1060 | -59.31% | **True** |
| TCS | 1d | 1d | 379 | 51.7% | **55.1%** | 49.9% | 49.3% | 46.7% | 45.9% | 54.1% | 0.2498 | 0.0525 | -7.28% | False |
| TCS | 1d | 5d | 377 | 51.2% | **54.4%** | 46.2% | 50.9% | 49.3% | 46.2% | 50.9% | 0.2563 | 0.0604 | -66.63% | False |
| TCS | 1d | 10d | 374 | 50.0% | 46.8% | 55.1% | 52.4% | 55.1% | 46.3% | **58.0%** | 0.2576 | 0.1104 | +69.13% | False |
| HDFCBANK | 1d | 1d | 379 | **53.0%** | 45.9% | 45.4% | 47.8% | 47.2% | 45.4% | 45.6% | 0.2635 | 0.1112 | -37.87% | False |
| HDFCBANK | 1d | 5d | 377 | **50.9%** | 46.9% | 47.2% | 48.8% | 44.8% | 46.7% | 41.4% | 0.2833 | 0.2188 | -83.37% | False |
| HDFCBANK | 1d | 10d | 374 | **50.0%** | 42.8% | 46.5% | 46.0% | 39.3% | 44.4% | 40.6% | 0.2914 | 0.2181 | -96.16% | False |
| INFY | 1d | 1d | 379 | 52.5% | **54.4%** | 51.4% | 47.8% | 47.2% | 45.9% | 46.2% | 0.2526 | 0.0667 | -33.77% | False |
| INFY | 1d | 5d | 377 | 50.1% | 49.6% | 43.8% | 45.1% | 52.8% | **53.6%** | 46.7% | 0.2645 | 0.0933 | -74.38% | False |
| INFY | 1d | 10d | 374 | 50.0% | 52.1% | 46.8% | 47.1% | **56.1%** | 48.1% | 49.7% | 0.2663 | 0.0943 | -80.62% | False |
| ICICIBANK | 1d | 1d | 379 | **47.5%** | 47.2% | 44.9% | 43.0% | **47.5%** | 46.7% | 44.3% | 0.2633 | 0.1120 | -21.99% | False |
| ICICIBANK | 1d | 5d | 377 | 49.3% | 50.7% | 53.3% | 52.5% | **54.4%** | 50.1% | 46.9% | 0.2605 | 0.1205 | -67.11% | False |
| ICICIBANK | 1d | 10d | 374 | 51.1% | **51.6%** | 49.2% | 50.8% | 48.7% | 40.4% | 44.6% | 0.2850 | 0.1967 | -81.53% | False |
| NIFTY50 | 1d | 1d | 378 | 52.1% | 51.6% | **55.8%** | 54.8% | 46.8% | 50.5% | 50.0% | 0.2521 | 0.0517 | -13.66% | False |
| NIFTY50 | 1d | 5d | 376 | 47.1% | 48.7% | **52.4%** | 49.2% | 46.8% | **52.4%** | 49.2% | 0.2647 | 0.1230 | -19.24% | False |
| NIFTY50 | 1d | 10d | 374 | 49.2% | 48.9% | 53.5% | 50.5% | **56.7%** | 52.4% | 48.7% | 0.2651 | 0.0791 | -63.31% | False |
| RELIANCE | 1h | 1h | 828 | 48.1% | **54.7%** | 50.7% | 50.2% | 51.4% | 52.5% | 53.4% | 0.2496 | 0.0161 | -23.54% | False |

### Aggregate Comparison Across All 19 Runs

| Model | Mean Dir Acc | Mean Brier Score | Mean Calibration Error (ECE) | Median OOS Net Return | Runs Beating Both Baselines |
|---|---:|---:|---:|---:|---:|
| **Baseline: Naive Persistence** | **49.87%** | **0.2505** | **0.0407** | +0.00% | — |
| **Baseline: Historical Drift** | 49.70% | 0.2551 | 0.0685 | -7.61% | — |
| **XGBoost** | 49.55% | 0.3166 | 0.2337 | -26.53% | 0 / 19 |
| **LightGBM** | 49.31% | 0.3232 | 0.2428 | -27.65% | 0 / 19 |
| **PyTorch GRU/LSTM** | **49.94%** | 0.3139 | 0.2126 | -16.01% | 0 / 19 |
| **Temporal Transformer** | 49.02% | 0.3536 | 0.2791 | -32.10% | 0 / 19 |
| **Calibrated Ensemble** | 49.06% | **0.2627** | **0.1019** | -37.87% | **2 / 19** |

### Scientific Verdict: Does AegisQuant AI Currently Have Measurable Predictive Value?
**Honest Answer: Not consistently across the NSE universe yet.**
- On ~486 daily candles using purely price/volume technical indicators, uncalibrated tree and neural models exhibit **probabilistic overconfidence** (`ECE = 0.21–0.28`, `Brier = 0.31–0.35`) and **do not consistently outperform** naive persistence (`49.87%`) or historical drift (`49.70%`) out of sample.
- The validation-weighted calibration layer successfully cuts calibration error by more than half (`ECE` drops to `0.1019`, `Brier` to `0.2627`), and localized pockets of edge appeared (`RELIANCE 1d` ensemble `53.6%` / `+12.19%` net; `NIFTY50 1d` XGBoost `55.8%`), **but** aggregate out-of-sample returns after `15 bps/turn` transaction costs remain negative (`-37.87%` median).
- **Conclusion**: Purely univariate OHLCV technical features on 2 years of daily data are insufficient for consistent live alpha. Our strict walk-forward validation and risk gates successfully prevented deploying uncalibrated/overfit signals as live recommendations.

---

## 4. NSE Market Scanner Results (Genuine Data)

Executed `scan_nse_universe()` across 20 NSE equities:
- **Detected Counts**: `STRONG_BULLISH_MOMENTUM`: 5, `STRONG_BEARISH_MOMENTUM`: 1, `UNUSUAL_VOLUME`: 1, `BREAKOUT_CANDIDATE`: 1, `BREAKDOWN_CANDIDATE`: 1, `TREND_REVERSAL`: 5, `HIGH_VOLATILITY`: 6.
- **Top Ranked Signals**:
  1. `AXISBANK` (`₹1,467.50`, `+3.05%`, score `+17.82`): `BREAKOUT_CANDIDATE`, `HIGH_VOLATILITY`
  2. `HAL` (`₹5,484.50`, `+0.17%`, score `+15.92`): `STRONG_BULLISH_MOMENTUM`
  3. `ICICIBANK` (`₹1,674.00`, `+0.84%`, score `+15.54`)
  4. `HINDUNILVR` (`₹2,198.80`, `-0.95%`, score `+14.52`): `STRONG_BULLISH_MOMENTUM`
  5. `HDFCBANK` (`₹867.65`, `+1.60%`, score `+14.48`): `TREND_REVERSAL`

---

## 5. Known Issues & Production Blockers

### Known Issues
1. **EOD Staleness Sensitivity Over Weekends**: Yahoo Finance timestamps daily NSE candles at `00:00 IST`. By Tuesday `01:22 IST` (before Dec 14 EOD settles on Yahoo), Friday's `2026-12-11` candle is `97.4h` old, exceeding the `96h` daily threshold and marking data `STALE`.
2. **Truncated `.BO` BSE Equity History**: `RELIANCE.BO` returned only 20 daily candles from Yahoo Finance compared to 486 on `.NS`.
3. **2024 Holiday Gaps**: `INDIA_MARKET_HOLIDAYS` currently covers 2025–2026, causing 2024 exchange holidays to surface as `4–5` missing-candle alerts in 2-year scans.

### Production Blockers (Before Real-Capital / Live Deployment)
1. **Licensed Real-Time Indian Market Data Feed**: Must integrate an authorized NSE/BSE vendor (e.g., NSE Data & Analytics, TrueData, Global Datafeeds, or SEBI-registered broker WebSocket APIs) for live intraday/EOD feeds and official corporate actions.
2. **Richer Alpha Feature Set**: Achieving positive post-cost OOS alpha requires cross-sectional & market-microstructure features beyond OHLCV: India VIX, NIFTY breadth, FII/DII daily cash/derivatives flows, sector relative strength, earnings calendar surprises, and live authorized news wires.
3. **Longer Training Windows (5–10 Years)**: 2 years (~486 daily bars) is too short for deep sequence models (LSTM/Transformer) to generalize across full bull/bear macro cycles without overfitting.
4. **Live Prediction Maturity Accumulation**: Continuous scheduled Celery runs must accumulate matured forward predictions over weeks/months to populate real-time calibration curves on the Historical Accuracy Dashboard (`/accuracy`).
