# PHASE 11 — INDEPENDENT AUDIT: `momentum_continuation` (+147.53% / Sharpe 1.22)

**Audited Database Run ID**: `756dc412-1bae-4b7f-9ddc-da219bcf8fdc` (`StrategyResearchRun`, PostgreSQL 16)  
**Original Experiment Preservation**: Zero rows altered or deleted; all counterfactual stress tests executed read-only.  
**Execution Control**: `ALLOW_LIVE_EXECUTION=False`  
**Independent Verdict**: **`RESEARCH CANDIDATE`** (NOT validated for direct paper/capital deployment).

---

## A. Return Calculation & Portfolio Accounting Audit

Independent reconstruction directly from the 330 `research_trade_attributions` ledger rows and the daily simulation loop (`backend/app/quant/research/strategies.py`):

| Accounting Metric | Reported Value | Independent Ledger Audit | Discrepancy / Finding |
|---|---:|---:|---|
| **Return Type** | `+147.53%` | **Compounded** | Position sizing (`equity_now / 5`) scales dynamically with prior profits/losses (max single-trade notional reached **₹591,067.94**, vs ₹200k initial). Additive uncompounded sum of closed % returns is **+485.46%**. |
| **Starting Equity** | ₹1,000,000.00 | ₹1,000,000.00 | Match. |
| **Ending Equity (`2026-12-11`)** | **₹2,475,313.06** | Closed: ₹2,356,649.64 + Open MTM: +₹118,663.42 | **+₹118,663.42 unrealized MTM gap** (`11.87%` of initial equity) comes from open positions held at `period_end` that do not appear in closed `research_trade_attributions`. |
| **Closed Trades (`n`)** | `330` | `330` (`STOP_LOSS: 190`, `TIME_EXIT: 140`) | Exact match (`41` unique stocks traded). |
| **Closed Gross P&L** | +₹1,874,611.89 (`187.46%`) | +₹1,874,611.89 | Exact match (`0.00` discrepancy). |
| **Brokerage** | — | ₹13,920.00 | Exact match (`₹20` cap × legs). |
| **Statutory Charges** | ₹321,773.47 (incl. Brok) | Brok ₹13,920 + Stat ₹307,853.47 = **₹321,773.47** | Exact match (STT 0.1% both sides, Stamp, NSE, SEBI, GST, ₹15.93 DP). |
| **Slippage & Impact** | ₹196,188.78 | ₹196,188.78 | Exact match. |
| **Closed Net P&L** | **₹1,356,649.64** | `1,874,611.89 - 321,773.47 - 196,188.78 = ₹1,356,649.64` | **0.00** paisa arithmetic discrepancy. |
| **Concurrent Open Positions** | Max `5` slots | Strict open-to-open: **`5`** (`max_same_day = 9` on close/re-enter handoff) | Zero uncovered same-symbol overlapping trades (`False`). Strictly cash-constrained (`<= 1.0x` leverage, `4%` minimum cash buffer). |

---

## B. Walk-Forward & Leakage Audit

| Check | Status | Audit Evidence & Caveats |
|---|---|---|
| **Chronological Train/Test Split** | **PASS** | `2016-12-19..2022-12-12` (`60%`) strictly precedes `2022-12-13..2026-12-11` (`40%`, `987` trading days). |
| **Nested Parameter Selection** | **PASS (for outer OOS)** | Parameters (`hold=20d`, `atr=3.2x`, `PARTIAL_BOOKING`, `inner_val_sharpe=1.30`) selected solely inside inner validation `2020-06-23..2022-12-12`; never tuned on `2022-12-13..2026-12-11`. |
| **Feature Normalization / Rank Leakage** | **PASS** | Cross-sectional `ret_60d` rank calculated using only equities present on `cur_dt`. Indicators use strictly causal `.rolling()` / `.ewm()`. |
| **Regime Scaler Cutoff (Short-History Equities)** | **MINOR CAVEAT** | `detect_market_regimes()` fits Gaussian HMM on `55%` of each symbol's history. For `ETERNAL` (`1,332` bars starting `2021-07-23`), `55%` extends into `2024`. *Mitigation*: `momentum_continuation` trades `STRONG_BULLISH` / `SIDEWAYS` (99%+ of bars) and only gates `STRONG_BEARISH`; removing HMM altogether alters minimal signals. |
| **Survivorship Bias** | **SIGNIFICANT CAVEAT** | All `43` universe stocks are surviving liquid 2026 NSE listings (`EW_UNIVERSE = +177.10%` over the same OOS period!). Failed/demoted 2016–2022 momentum leaders are absent. |
| **Corporate Action Adjustments** | **PASS** | Yahoo `auto_adjust=True` (splits/bonuses/dividends adjusted) + ticker remapping (`TATAMOTORS → TMPV`, `ZOMATO → ETERNAL`). |

---

## C. Execution Integrity & Microstructure Stress Tests

Direct code inspection (`backend/app/quant/research/strategies.py` lines 322–492) identified **three optimistic execution assumptions** in the original Phase 11 simulator:
1. **Intraday Same-Bar Trail Lookahead**: Line 330 updated `pos["sl"]` using **today's High** and checked `PARTIAL_BOOKING` (`h >= tgt1`, raising stop to breakeven) **before** checking `l <= pos["sl"]` on line 355.
2. **Stop-Loss Gap-Down Assumption**: Line 356 filled stops at exact `pos["sl"]` even when overnight `open < pos["sl"]`.
3. **Same-Bar Close Execution**: Signals evaluated on `close[t]` filled at `close[t]` rather than next-bar open (`open[t+1]`).

### Counterfactual Stress-Test Impact (Read-Only Re-Simulation on Exact OOS Period)

| Variant | Net Return | CAGR | Max Drawdown | Sharpe | Sortino | Expectancy / Trade | `p`-Value | Delta vs Reported |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| **Reported (`strategies.py`)** | **+147.53%** | +26.04% | 26.72% | **1.22** | 1.77 | +1.471% | 0.000 | Baseline |
| **`C2`: Causal Trail + Gap-Aware SL (`23` gaps, -₹167.8k extra loss)** | **+106.19%** | +20.29% | **32.81%** | **1.00** | 1.41 | +1.210% | 0.008 | **-41.34% net / +6.09% DD** |
| **`C3`: Next-Bar Open + Causal Trail + Gap SL + 1.5x Slippage** | **+95.38%** | +18.65% | **34.73%** | **0.93** | 1.31 | +1.127% | **0.012** | **-52.15% net / +8.01% DD** |

**Execution Conclusion**: Removing intraday path optimism and adding overnight gaps + `open[t+1]` execution slashes cumulative net return by **`52.15` percentage points** (`+147.53% → +95.38%`), drops Sharpe from `1.22 → 0.93`, and pushes Max Drawdown to **`34.73%`**. Real partial fills on high-liquidity names (`ADV >= ₹76.5 Cr`) are feasible at `₹2–5L` ticket size without breaching 5% ADV caps, though mid/smallcap opening spreads tighten realism further.

---

## D. Benchmark Fairness (`NIFTY50_PASSIVE` vs Equal-Weight Universe)

Over the overlapping market trading window (`2022-12-14` → `2026-12-11`, `985` NIFTY 50 sessions, initial `₹1,000,000.00`):

| Metric | `NIFTY50_PASSIVE` (Exact Audited) | `EW_UNIVERSE` (43 Survivors) | `momentum_continuation` (Reported) | `momentum_continuation` (`C3` Realistic) |
|---|---:|---:|---:|---:|
| **Ending Equity** | ₹1,389,141.65 | ~₹2,771,000 | ₹2,475,313.06 | ₹1,953,800 (approx) |
| **Net Return** | **+38.91%** *(39.30% from Dec 13 union)* | **+177.10%** | +147.53% | **+95.38%** |
| **CAGR** | **+8.77%** | ~+29.7% | +26.04% | **+18.65%** |
| **Max Drawdown** | **15.77%** | — | **26.72%** | **34.73%** *(2.2× NIFTY DD)* |
| **Annualized Vol** | **12.86%** | — | **20.31%** | — |
| **Sharpe Ratio** | **0.72** | — | 1.22 | **0.93** |
| **Sortino Ratio** | **1.02** | — | 1.77 | **1.31** |
| **Market Exposure** | 100.0% | 100.0% | 99.9% | 99.9% |

**Benchmark Reality Check**: Under strict realistic execution (`C3`), Momentum (`+95.38%`) beat `NIFTY50_PASSIVE` (`+38.91%`), **lagged Equal-Weight of the same 43 surviving stocks (`+177.10%`)**, and took **`2.2×` NIFTY 50's Max Drawdown (`34.73%` vs `15.77%`)** for only a `0.21` Sharpe edge (`0.93` vs `0.72`).

---

## E. Robustness, Concentration & Ablation Results

### 1. Extreme Stock Concentration (`BSE`, `SUZLON`, `MCX`)
Just **3 `SMALLCAP LIQUID` stocks** (`68` trades out of `330`) generated **`+₹1,023,684.31`** — accounting for **`75.5%`** of the entire closed profit (`₹1,356,649.64`) across `41` stocks:
- **Top 5 Stocks**: `BSE` (+₹389,590.44, 28 tr), `SUZLON` (+₹364,551.08, 16 tr), `MCX` (+₹269,542.79, 24 tr), `ETERNAL` (+₹126,743.94, 22 tr), `KOTAKBANK` (+₹114,786.01, 6 tr).
- **Bottom 5 Stocks**: `CDSL` (-₹167,178.08, 10 tr), `PERSISTENT` (-₹158,492.68, 18 tr), `NTPC` (-₹85,413.26, 8 tr), `VBL` (-₹78,305.11, 8 tr), `TATASTEEL` (-₹56,677.42, 6 tr).

### 2. Chronological Fold Instability (`F1–F4`)
- **`F1` (`2022-12-13..2024-01-18`)**: `83` trades, `57.8%` WR, **+₹883,604.71**
- **`F2` (`2023-12-21..2025-01-10`)**: `83` trades, `50.6%` WR, **+₹830,347.74**
- **`F3` (`2025-01-06..2025-12-19`)**: `82` trades, `42.7%` WR, **-₹320,233.09** *(24-month downturn starts)*
- **`F4` (`2025-12-01..2026-12-09`)**: `82` trades, `45.1%` WR, **-₹37,069.72** *(in `C2` realistic: `-₹218,793.67`)*

### 3. Leave-One-Out Stress Tests (Closed Ledger)

| Ablation Test | Closed `n` | Closed Net P&L | Avg Trade % | 95% Bootstrap CI | `p`-Value | Surviving Edge? |
|---|---:|---:|---:|---|---:|---|
| Full Closed Ledger | 330 | +₹1,356,649.64 | +1.471% | `[+0.502%, +2.431%]` | `0.000` | Yes |
| **Excluding Best Stock (`BSE`)** | 302 | +₹967,059.20 | +1.194% | `[+0.324%, +2.120%]` | **`0.003`** | Passes (`-28.7%` P&L) |
| **Excluding Best Fold (`F1`, 2023)** | 242 | +₹500,791.20 | +0.611% | **`[-0.407%, +1.675%]`** | **`0.110`** | **FAILS `p<0.05`** (CI crosses 0) |
| **Excluding Both `BSE` & `F1`** | 223 | +₹355,232.54 | +0.522% | **`[-0.498%, +1.580%]`** | **`0.163`** | **FAILS** (statistically indistinguishable from 0) |

### 4. Cap-Tier, Regime, Sector & Horizon Sensitivity
- **Cap Tiers (`15d`, `2.5x ATR`)**: `NIFTY 50` (`+20.44%`, Sharpe `0.40`, `p=0.154`), `NEXT 50` (`+18.34%`, Sharpe `0.54`, `p=0.105`), `MIDCAP` (`+17.66%`, Sharpe `0.51`, `p=0.117`), `SMALLCAP` (`+42.32%`, Sharpe `0.98`, `p=0.021`). Large-cap momentum alone failed to beat passive NIFTY 50.
- **Regimes**: Outsized edge concentrated in `STRONG_BULLISH_HIGH_VOL` (`61` trades, `+4.49%/tr`) & `NORMAL_VOL` (`+1.34%/tr`), while `SIDEWAYS_NORMAL_VOL` lost money (`44` trades, `34.1%` WR, **`-1.43%/tr`**).
- **Holding Period (`2.5x ATR` trail)**: `1d`: `-95.63%`, `3d`: `-10.83%`, `5d`: `+29.50%`, `10d`: **`+88.98%` (Sharpe `0.90`)**, `15d`: `+81.58%`, `20d`: `+68.87%`. Peak Sharpe also depended heavily on wider `3.2x` ATR stops (`inner_val` `2.0x ATR` failed: `-9.37%` to `-7.44%`).

---

## F. Independent Strategy Classification

### Classification: **`Research candidate`** (Do NOT promote directly to live or standalone paper-trading signal routing)

**Rationale**:
1. Removing same-bar trailing lookahead, same-bar close entries, and gap-down optimism cuts net return from **`+147.53% → +95.38%`**, Sharpe **`1.22 → 0.93`**, and blows Max Drawdown out to **`34.73%`** (`2.2×` NIFTY 50 passive).
2. **`75.5%`** of closed net profit originated from just **3 small-cap post-2022 bull winners** (`BSE`, `SUZLON`, `MCX`) in a **survivorship-biased 2026 constituent universe** (`EW_UNIVERSE = +177.10%`).
3. Excluding Fold `F1` (`2023`) drops remaining performance (`2024–2026`, `n=242`) to **`p = 0.110` (`95% CI [-0.41%, +1.68%]`)**, with **two consecutive losing years (`F3` 2025 & `F4` 2026)** and severe losses in sideways/low-vol markets.
4. **Upgrade Path**: Pair momentum ranking with `NIFTY50 < SMA100` cash-allocation throttling, re-engineer `strategies.py` to enforce `C3` next-bar open + prior-bar trail + gap-SL mechanics natively, and re-validate over a survivorship-free constituent universe before reconsidering for `PAPER_CANDIDATE`.
