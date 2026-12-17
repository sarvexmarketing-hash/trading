# AegisQuant AI — Phase 10 Production Readiness Assessment

**Assessment Date**: 2026-12-15 (IST)  
**Target Environment**: Institutional Research, Walk-Forward Backtesting & Paper Trading (Real-Money Execution Remains Disabled: `ALLOW_LIVE_EXECUTION=false`)

---

## 1. Ready for Production (Research & Paper Trading)

| Component | Evidence & Justification |
|---|---|
| **PostgreSQL 16 + Alembic Migrations** | 22 normalized tables verified; forward & rollback (`downgrade -1` / `upgrade head`) tested; 33,833 genuine NSE/BSE candles persisted with zero synthetic mixing. |
| **Data Validation & Reliability Engine** | `ProviderMonitor` retries, IST-timezone gap detection, NaN filtering, and strict `UNAVAILABLE` / `STALE` non-fallback gates verified. |
| **Causal Technical Analysis & 51-Feature Pipeline** | Zero look-ahead invariance verified by prefix-truncation unit tests (`< 1e-6`). |
| **GARCH(1,1) & EWMA Volatility Forecasting** | Stationary MLE `GARCH(1,1)` and EWMA (`lambda=0.94`) adapt stop-losses proportionally (`3.32%` to `10.37%`) and improve risk-adjusted Sharpe (`-0.07 → +0.08`). |
| **9-Sector Rotation & Breadth Engine** | Ablation confirmed Sector RS is the highest-value feature group (`-4.54% → +3.15%` mean net return when included). |
| **Dynamic Regime Ensemble (`NORMAL_VOLATILITY` / `SIDEWAYS` / `STRONG_BEARISH` / Large-Cap & `NIFTY50`)** | Cuts Brier (`0.2994 → 0.2519`), ECE (`0.1970 → 0.0456`), and MaxDD (`37.68% → 14.42%`); accepted trades positive in `SIDEWAYS` (`+21.84 bps`), `STRONG_BEARISH` (`+14.13 bps`), `NORMAL_VOLATILITY` (`+15.70 bps`), Large-Cap (`+14.76 bps`), and `NIFTY50` (`+29.03 bps`). |
| **Independent Risk Engine & Paper Trading Ledger** | Hard drawdowns, daily loss, sector caps, circuit breaker, Indian charges (`IndianCostModel`), JWT auth (`bcrypt`), RBAC, and audit logging verified. |
| **Next.js 16 Institutional UI (17 Routes)** | Production Turbopack build passes cleanly across all dashboards including `/quant` and `/accuracy`. |

---

## 2. Needs Improvement Before Any Capital Allocation

| Component | Gap Observed in Phase 9 Audit | Required Action for Phase 10 |
|---|---|---|
| **Sample Depth & Survivorship Bias** | 2–3 years (`508–807` bars) on surviving 2026 constituents only. | Ingest 8–10 years of NSE Bhavcopy history including historical NIFTY constituent additions/removals. |
| **Licensed Real-Time Indian Market Data** | `yahoo_finance_delayed` is delayed, triggers `STALE` over long weekends, and truncates `.BO` equities (`20` bars). | Integrate authorized NSE/BSE real-time/EOD vendor feed (TrueData / Global Datafeeds / NSE Data). |
| **`STRONG_BULLISH` Regime Handling** | Accepted trades lost `-28.56 bps` in `STRONG_BULLISH` due to counter-trend mean-reversion signals. | Enforce trend-following long bias (suppress counter-trend shorting) when `primary_regime == STRONG_BULLISH`. |
| **Live Prediction Maturity Accumulation** | Newly deployed database has limited matured live forward predictions. | Run scheduled Celery `1d`/`5d` predictions continuously for 60–90 trading days to validate live calibration curves. |
| **Historical News Archive** | RSS news ingestion works live (`16` articles), but lacks multi-year historical archive for backtesting. | Archive daily RSS/corporate announcements in PostgreSQL over time before enabling sentiment weights in backtests. |

---

## 3. Should Be Disabled (Based on Empirical Evidence)

| Component | Empirical Evidence | Action |
|---|---|---|
| **Active ML Signals in `LOW_VOLATILITY` Regimes** | Accepted trades hit only `38.10%` (`-88.96 bps` mean net return, `n=126`) vs `+8.55 bps` counterfactual on rejected bars. | **DISABLE** active ML trade generation when `volatility_regime == LOW_VOLATILITY` (force `NO_TRADE`). |
| **Active ML Signals on `MID`-Cap Cohort** | Accepted trades returned `-27.66 bps` (`49.28%` hit rate, `n=345`) vs `+1.52 bps` on rejected bars. | **DISABLE** automated mid-cap signal generation until higher-frequency / FII-DII / liquidity features are added. |
| **Options & Derivatives Analytics (`options.py`)** | No authorized NSE option-chain feed connected. | **KEEP DISABLED** (`DISABLED_NO_AUTHORIZED_FEED`); never enable with synthetic/scraped unreliable data. |
| **News Sentiment in Historical Backtests** | Zero historical archive prior to Dec 2026. | **DISABLE** in historical simulations; keep strictly as live contextual modifier (`<= 8%` weight). |
| **Live Real-Money Order Execution** | Aggregate OOS returns do not beat passive historical drift (`+63.35%`) consistently across all regimes. | **KEEP DISABLED** (`ALLOW_LIVE_EXECUTION=false`). |
