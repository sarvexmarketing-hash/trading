# AEGISQUANT AI — PHASE 11 REPORT
## Quantitative Strategy Research, Cost Optimization & Edge Discovery

**Research Period Covered**: 10-Year Historical NSE Window (`2016-12-19` → `2026-12-11`)  
**Untouched Out-of-Sample (OOS) Evaluation Window**: `2022-12-13` → `2026-12-11` (**987 trading days**, ~3.9 years)  
**Expanded Genuine Dataset**: **52 NSE Instruments** (`43` Equities across NIFTY 50 (`27`), NIFTY Next 50 (`7`), NIFTY Midcap (`5`), Smallcap Liquid (`4`) + `9` Benchmark/Sector Indices; `100%` `yahoo_finance_delayed`, `0` synthetic demo candles in research DB)  
**Execution Guard**: `ALLOW_LIVE_EXECUTION=False` throughout.

---

## 1. Executive Research Findings

1. **Root Cause of Phase 10 Underperformance Identified**:
   - In Phase 10, `dynamic_ensemble` produced `+7.62%` summed gross trade returns on 807 bars (`38` accepted buys / `38` exits = `76` fills) yet lost **`-1.71%`** net because 5-day swing churn suffered `~36.4 bps` round-trip delivery friction (`₹8,689.57` statutory/brokerage + `₹3,436.42` slippage) and forced `HORIZON_EXIT` closures before multi-week moves could play out.
   - Furthermore, on a longer OOS window, Phase 10's `max_consecutive_losses=3` hard halt permanently froze `3,238` subsequent signals after just `25` entries.
2. **Slower Horizons + Partial Profit Booking Unlock Real Net Alpha**:
   - Across `1d → 20d` sweeps, holding `1d–3d` in Indian cash-equity delivery resulted in `-10.83%` to `-95.86%` net returns despite positive gross gains (`+35%` to `+142%`).
   - Extending the horizon to **`15d–20d`** combined with **`PARTIAL_BOOKING`** (50% profit capture at `Target 1` + stop moved to breakeven) and causal **nested walk-forward parameter selection** (`[35%..60%]` inner validation window) yielded **positive, statistically significant OOS net alpha** after all Indian costs.
3. **One Strategy Qualified for Paper-Trading Advancement (`PAPER_CANDIDATE`)**:
   - **`longer_horizon_swing`** (15-bar GradientBoosting `P(Up) >= 0.56` + `close > SMA100` + `LOW_VOLATILITY` veto; `20d` max hold, `PARTIAL_BOOKING`, `3.2x` ATR stop):
     - **Net Return**: **`+98.88%`** (`+19.19%` CAGR) vs `NIFTY50_PASSIVE` `+39.30%` (**+59.58% excess**)
     - **Sharpe / Sortino / MaxDD**: **`1.10`** / **`1.67`** / **`16.93%`**
     - **Bootstrap 95% CI**: **`[+0.395%, +2.191%]` per trade**, **`p = 0.003`**, **`3/4` positive chronological folds**.

---

## 2. Architecture & Schema Upgrades Delivered

- **Alembic Migration `f3886aeb3a6b`** (`upgrade` / `downgrade -1` / `upgrade` verified on PostgreSQL 16): added `strategy_research_runs` and `research_trade_attributions`.
- **Modular Research Engine (`backend/app/quant/research/`)**:
  - `costs.py`: Itemized Indian Delivery (`DELIVERY_STD`, `DELIVERY_ZERO_BROK`) & Intraday (`INTRADAY_MIS`) cost + Almgren-Chriss liquidity/slippage attribution matrix.
  - `phase10_audit.py`: Trade-level reconciliation of Phase 10 signals, risk vetoes, executions, MFE/MAE, and cost drag.
  - `strategies.py`: 8 independent research strategies, 5 exit architectures, `[1,2,3,5,10,15,20]d` horizon sweep, and nested chronological walk-forward optimizer (`[0..60%]` dev / `[35%..60%]` inner val / `[60%..100%]` untouched OOS).
  - `validation.py`: 2,000-resample deterministic bootstrap CIs, chronological 4-fold stability, regime/sector breakdown, and promotion classifier.
- **API & Quant Lab Dashboard**:
  - New endpoints under `/api/v1/quant/research/` (`summary`, `runs/{id}`, `cost-matrix`, `audit-phase10`) wired into [Quant Lab UI](/Users/javedsayed/Downloads/trade/frontend/src/app/quant/page.tsx) (`Alpha Research (P11)`, `Holding & Costs`, `Trade & P10 Audit` tabs).

---

## 3. Nested Walk-Forward Out-of-Sample Leaderboard (`2022-12-13` → `2026-12-11`)

Benchmarks over exact 987-day OOS window: **`NIFTY50_PASSIVE`: `+39.30%`** | **`EW_UNIVERSE (43 stocks)`: `+177.10%`**.

| Strategy | Status | Hold / Exit / Stop | `n` | Gross % | Net % | CAGR | Sharpe / Sortino | MaxDD | PF | Expectancy (95% CI) | `p`-val | Costs + Slippage (INR) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
| **`longer_horizon_swing`** | **PAPER_CANDIDATE** | 20d · PARTIAL · 3.2x | 309 | +135.43% | **+98.88%** | **+19.19%** | **1.10 / 1.67** | **16.93%** | 1.52 | +1.274% [`+0.40%`, `+2.19%`] | **0.003** | ₹365,577 |
| **`momentum_continuation`** | RESEARCH_CANDIDATE | 20d · PARTIAL · 3.2x | 330 | +187.46% | **+147.53%** | **+26.04%** | **1.22 / 1.77** | 26.72% | **1.56** | +1.471% [`+0.50%`, `+2.43%`] | **0.000** | ₹517,962 |
| **`sector_relative_strength`** | RESEARCH_CANDIDATE | 20d · VOL_TRAIL · 2.6x | 334 | +103.07% | **+66.03%** | +13.82% | 0.73 / 1.03 | 33.06% | 1.33 | +0.893% [`+0.02%`, `+1.84%`] | 0.022 | ₹412,680 |
| **`multi_timeframe_confirmation`** | RESEARCH_CANDIDATE | 20d · PARTIAL · 3.2x | 303 | +83.38% | **+53.12%** | +11.49% | 0.78 / 1.21 | 19.70% | 1.33 | +0.828% [`+0.04%`, `+1.69%`] | 0.0195 | ₹294,200 |
| **`trend_following`** | RESEARCH_CANDIDATE | 15d · PARTIAL · 3.2x | 341 | +75.32% | **+46.14%** | +10.17% | 0.76 / 1.08 | 29.12% | 1.27 | +0.581% [`-0.09%`, `+1.26%`] | 0.049 | ₹337,180 |
| **`vol_contraction_expansion`** | RESEARCH_CANDIDATE | 15d · PARTIAL · 3.2x | 372 | +73.46% | **+40.88%** | +9.15% | 0.65 / 0.96 | 29.48% | 1.20 | +0.474% [`-0.17%`, `+1.12%`] | 0.0695 | ₹383,279 |
| **`breakout_confirmation`** | UNDERPERFORMING | 10d · PARTIAL · 3.2x | 452 | +42.81% | **-0.86%** | -0.22% | 0.07 / 0.09 | 38.82% | 1.04 | +0.087% [`-0.47%`, `+0.68%`] | 0.399 | ₹408,487 |
| **`mean_reversion`** | UNDERPERFORMING | 10d · TRAIL · 3.2x | 105 | -0.45% | **-8.29%** | -2.19% | -0.27 / -0.25 | 21.46% | 0.83 | -0.377% [`-1.34%`, `+0.71%`] | 0.7635 | ₹78,407 |

---

## 4. Universe Audit, Data Integrity & Leakage Checks

- **Expanded Universe (`/tmp/phase11_universe_audit.json`)**: `52` total NSE instruments (`43` equities, `9` indices), `0` failed downloads. Average daily liquidity exceeded `₹76.5 Cr` across every equity (`KPITTECH` lowest at `₹76.5 Cr`, large-caps `₹392–3,029 Cr`).
- **Short History Disclosed Honestly**: `ETERNAL` (listed July 2021, `1,332` bars) and `KPITTECH` (April 2019, `1,890` bars); `TATAMOTORS` mapped to `TMPV.NS` (`2,467` bars); `ZOMATO` mapped to `ETERNAL.NS`.
- **Survivorship Bias Acknowledged**: All 43 equities are surviving liquid 2026 constituents (delisted/failed 2016 NSE companies absent from Yahoo Finance). Therefore OOS equity returns above `+40%` partly reflect post-2023 Indian bull drift (`EW_UNIVERSE +177.10%`).
- **Tests & Build Verification**: Backend `pytest -v` passed **34/34**; Frontend `npm run build` compiled **18/18** routes cleanly.
