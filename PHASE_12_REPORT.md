# AEGISQUANT AI — PHASE 12 REPORT
# QUANTITATIVE INTEGRITY, EXECUTION REALISM & STRATEGY ROBUSTNESS

**Date:** 2026-12-15  
**Repository:** `/Users/javedsayed/Downloads/trade`  
**Execution Mode:** Research & Simulation Only (`ALLOW_LIVE_EXECUTION=false` verified)  
**Audit Engine:** `phase12_causal_v1` (with 25-bar purged & embargoed nested walk-forward)  
**Legacy Record Preservation:** All **37** original Phase 11 `strategy_research_runs` rows remain 100% intact in PostgreSQL.

---

## 1. Executive Verdict

> [!CAUTION]
> **NO STRATEGY PASSES PROMOTION TO ROBUST PAPER-TRADING CANDIDATE UNDER STRICT CAUSAL RULES.**  
> Eliminating look-ahead execution artifacts, imposing a 25-bar purge/embargo barrier before out-of-sample (OOS) testing, enforcing conservative gap-down open stop fills, and exposing concentration and fold-decay show that AegisQuant's Phase 11 headline edge was substantially overstated.

| Finding Area | Phase 11 Legacy Claim | Phase 12 Causal Reality | Honest Verdict |
| :--- | :--- | :--- | :--- |
| **`longer_horizon_swing`** | `+98.88%`, Sharpe `1.10`, MaxDD `16.93%` (`PAPER_CANDIDATE`) | **`+19.37%`**, Sharpe `0.34`, MaxDD `28.07%`, `p=0.175` (**-79.51 pp**) | **Demoted to `Research only`** (trails `NIFTY50` `+39.30%`) |
| **`momentum_continuation`** | `+147.53%`, Sharpe `1.22`, MaxDD `26.72%` (`RESEARCH_CANDIDATE`) | **`+95.59%`**, Sharpe `0.95`, MaxDD `23.83%`, `p=0.009` (**-51.94 pp**) | **`Research only`** (fails MaxDD `<=18%`, fails excl-Top3 `+8.55%` `p=0.2765`, fails excl-F1 `p=0.185`) |
| **Momentum Excl Top-3 (`BSE`, `SUZLON`, `MCX`)** | Not run in Phase 11 core | **`+8.55%`**, CAGR `2.12%`, Sharpe `0.21`, MaxDD `31.07%`, **`p=0.2765`** | **87.04 pp edge loss** without 3 extreme winners |
| **Benchmark (`EW_UNIVERSE`, identical dates)** | Not benchmarked daily in Phase 11 core | **`+133.44%`**, CAGR `24.17%`, Sharpe `1.50`, MaxDD `16.33%` | Active strategies **underperform passive equal-weight** by `-37.85 pp+` |
| **Survivorship Bias** | Implicit 2026 active roster | **`SURVIVORSHIP_BIASED_PARTIAL_PIT`** (`7/9` delisted/merged missing in Yahoo) | Explicit bias warning enforced on all historical backtests |

---

## 2. Database, Migration & Integrity Architecture Delivered

1. **Database Schema & Alembic Migrations**:
   - [backend/app/db/models.py](file:///Users/javedsayed/Downloads/trade/backend/app/db/models.py): Extended `StrategyResearchRun` with `execution_engine_version`, `survivorship_status`, `purge_embargo_bars`, `integrity_flags`, and widened `selection_status` (`String(64)`). Added normalized `HistoricalConstituent` table (`historical_constituents`).
   - Migrations verified via full PostgreSQL 16 `alembic upgrade head -> downgrade -1 -> upgrade head` cycles:
     - `e31a47c01fa8_phase12_causal_integrity_constituents.py`
     - `f4a92c1b0d33_widen_selection_status_length.py`
2. **Causal Simulation Engine (`phase12_causal_v1`)**:
   - [backend/app/quant/research/causal_engine.py](file:///Users/javedsayed/Downloads/trade/backend/app/quant/research/causal_engine.py): Next-bar `open[t+1]` entry, conservative gap-down open stop (`op <= prior_sl`), same-bar SL-before-target collision ordering, strictly prior-bar trailing stops, 25-bar purge/embargo walk-forward optimization, holiday/zero-volume/circuit-limit (`19.5%`)/stale-data/ADV-participation blocking, and timestamp-isolated ML training (`prepare_causal_symbol_frame`).
3. **Adversarial Execution Test Suite**:
   - [backend/tests/test_phase12_causal_execution.py](file:///Users/javedsayed/Downloads/trade/backend/tests/test_phase12_causal_execution.py): Deterministic `SYNTHETIC_ADVERSARIAL_FIXTURE` coverage (clearly segregated from real NSE data) — **7/7 passing** (also exposed and repaired a `.reset_index(drop=True)` label/inference alignment bug during causal ML framing!).
4. **Survivorship & Historical Constituent Probe**:
   - [backend/app/quant/research/survivorship.py](file:///Users/javedsayed/Downloads/trade/backend/app/quant/research/survivorship.py) & [backend/scripts/audit_phase12_survivorship.py](file:///Users/javedsayed/Downloads/trade/backend/scripts/audit_phase12_survivorship.py): Probed **17** historical NSE corporate events via Yahoo Finance and persisted constituent availability into `historical_constituents`.
5. **Backend API & Frontend Quant Lab Integrity UI**:
   - `GET /api/v1/quant/research/phase12-integrity` in [backend/app/api/v1/quant_research.py](file:///Users/javedsayed/Downloads/trade/backend/app/api/v1/quant_research.py).
   - **Research Integrity (P12)** tab in [frontend/src/app/quant/page.tsx](file:///Users/javedsayed/Downloads/trade/frontend/src/app/quant/page.tsx) displaying bias warnings, execution assumptions, Phase 11 vs Phase 12 table, concentration ablations, stress tests, fold stability, benchmarks, and historical constituent audit rows.

---

## 3. Core Empirical Comparison: Phase 11 Legacy vs Phase 12 Strictly Causal

Dataset: **43 active NSE equities** (`yahoo_finance_delayed`, `>=1,200` daily bars), total window **2,467 dates**, dev/inner-val cutoff **2022-12-12**, untouched **40% OOS window: `2022-12-13` → `2026-12-11` (`987` trading bars)**, initial capital **₹1,000,000**, Indian delivery statutory + brokerage + liquidity slippage.

| Strategy | P11 Legacy Net % | P12 Causal Net % | Bias Delta | P11 Sharpe | P12 Sharpe | P12 MaxDD % | P12 `p`-val | P12 Classification |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `momentum_continuation` | `+147.53%` | **`+95.59%`** | `-51.94 pp` | `1.22` | `0.95` | `23.83%` | `0.009` | `Research only` |
| `sector_relative_strength` | `+66.03%` | **`+69.18%`** | `+3.15 pp` | `0.73` | `0.80` | `22.38%` | `0.0175` | `Research only` |
| `multi_timeframe_confirmation` | `+53.12%` | **`+59.22%`** | `+6.10 pp` | `0.78` | `0.82` | `20.97%` | `0.017` | `Research only` |
| `trend_following` | `+46.14%` | **`+49.48%`** | `+3.34 pp` | `0.76` | `0.77` | `26.97%` | `0.044` | `Research only` |
| `vol_contraction_expansion` | `+40.88%` | **`+33.00%`** | `-7.88 pp` | `0.65` | `0.54` | `29.16%` | `0.118` | `Research only` |
| `longer_horizon_swing` | `+98.88%` | **`+19.37%`** | **`-79.51 pp`** | `1.10` | `0.34` | `28.07%` | `0.175` | `Research only` |
| `mean_reversion` | `-8.29%` | **`-10.21%`** | `-1.92 pp` | `-0.27` | `-0.34` | `23.87%` | `0.8215` | `Invalidated` |
| `breakout_confirmation` | `-0.86%` | **`-21.70%`** | `-20.84 pp` | `0.07` | `-0.33` | `45.94%` | `0.7665` | `Invalidated` |

**Benchmarks on exact OOS period (`2022-12-13` → `2026-12-11`):**
- `NIFTY50` Passive: **`+39.30%`** (CAGR `8.84%`, Sharpe `0.72`, Sortino `1.03`, MaxDD `15.77%`, AnnVol `12.86%`)
- `NIFTYBANK` Passive: **`+46.89%`** (CAGR `10.34%`, Sharpe `0.71`, Sortino `0.96`, MaxDD `18.32%`)
- `EW_UNIVERSE` (43 active NSE stocks rebalanced daily): **`+133.44%`** (CAGR `24.17%`, Sharpe `1.50`, Sortino `2.02`, MaxDD `16.33%`)
- `HIST_DRIFT_DEV_EXTRAPOLATED`: **`+170.86%`** (`10.11 bps/day` pre-OOS drift projection; non-tradable reference)

---

## 4. Detailed Findings Summary

- **Why `longer_horizon_swing` Collapsed (`+98.88%` -> `+19.37%`)**: In Phase 11, ML training rows up to `60%` overlapped future `15`-bar targets (`shift(-15)`) across the OOS start boundary and used `.reset_index()` index positions without strict timestamp alignment, combined with same-bar trailing lookahead and idealized gap fills. Purging 25 bars and enforcing causal open/gap-stop mechanics dropped win rate to `44.22%`, profit factor to `1.13`, net return to `+19.37%` (`₹243,874.25` costs, `₹125,045.38` slippage, `24` gap-down stops adding `₹86,558.40` extra loss), with negative F2/F3/F4 P&L (`F1=+393,938`, `F2=-52`, `F3=-46,329`, `F4=-157,286`).
- **Why `momentum_continuation` (`+95.59%`) Cannot Be Promoted**:
  1. **Outlier Concentration**: `BSE` (`48.68%` of net profit) + `SUZLON` (`33.08%`) + `MCX` (`5.24%`) drive nearly the entire return; removing all three yields **`+8.55%`** (`p=0.2765`).
  2. **Monotonic Chronological Decay**: `F1=+76.88%` (`2023`), `F2=+27.96%` (`2024`), `F3=-0.94%` (`2025`), `F4=-7.71%` (`2026`). Excluding `F1` leaves `p=0.185`.
  3. **Benchmark Failure**: Trails `EW_UNIVERSE` (`+133.44%`, Sharpe `1.50`, MaxDD `16.33%`) on both return and risk. Large-cap `NIFTY50_ONLY` momentum earns only `+31.18%` (`p=0.0765`), trailing `NIFTY50` (`+39.30%`).
  4. **Survivorship Bias**: Delisted/merged failures (`DHFL`, `RELCAPITAL`, `HDFC`, `LTI`, `MINDTREE`) are absent from Yahoo Finance.

See [CAUSAL_EXECUTION_SPECIFICATION.md](file:///Users/javedsayed/Downloads/trade/CAUSAL_EXECUTION_SPECIFICATION.md), [SURVIVORSHIP_BIAS_AUDIT.md](file:///Users/javedsayed/Downloads/trade/SURVIVORSHIP_BIAS_AUDIT.md), [STRATEGY_ROBUSTNESS_REPORT.md](file:///Users/javedsayed/Downloads/trade/STRATEGY_ROBUSTNESS_REPORT.md), and [PHASE_13_READINESS.md](file:///Users/javedsayed/Downloads/trade/PHASE_13_READINESS.md) for complete technical specifications and next-phase requirements.
