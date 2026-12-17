# PHASE 12 READINESS ASSESSMENT
## Quantitative Strategy Promotion, Controls & Go/No-Go Decision

---

## 1. Phase 11 Promotion Classifications

Based strictly on untouched 987-day OOS validation (`2022-12-13` → `2026-12-11`, `43` NSE equities, full Indian delivery costs):

| Strategy | Classification | Verified OOS Performance | Promotion Condition / Action |
|---|---|---|---|
| **`longer_horizon_swing`** | **`PAPER_CANDIDATE`** | `+98.88%` net (`+19.19%` CAGR), Sharpe `1.10`, MaxDD `16.93%`, `3/4` positive folds, `p=0.003` | **Promote to continuous Paper Trading Forward Ledger** with strict `LOW_VOLATILITY` veto active |
| **`momentum_continuation`** | `RESEARCH_CANDIDATE` | `+147.53%` net, Sharpe `1.22`, `p=0.0`, but MaxDD **`26.72%`** & negative F3–F4 (`-₹3.57L`) | Requires regime/breadth throttle or vol-scaling to bring MaxDD `< 18%` before paper promotion |
| **`multi_timeframe_confirmation`** | `RESEARCH_CANDIDATE` | `+53.12%` net, Sharpe `0.78`, `MaxDD 19.70%`, `3/4` folds positive (`p=0.0195`) | Nearly meets drawdown gate (`19.7%` vs `18%`); retain in Phase 12 ensemble refinement |
| **`sector_relative_strength`** | `RESEARCH_CANDIDATE` | `+66.03%` net, Sharpe `0.73`, `MaxDD 33.06%`, `p=0.022` | Needs defensive cash-allocation rule when no sector has `RS > +2%` |
| **`trend_following`** | `RESEARCH_CANDIDATE` | `+46.14%` net, Sharpe `0.76`, `MaxDD 29.12%`, `p=0.049` | Fails Bonferroni (`0.049 > 0.006`); weak in `F3–F4` |
| **`vol_contraction_expansion`** | `RESEARCH_CANDIDATE` | `+40.88%` net, Sharpe `0.65`, `MaxDD 29.48%`, `p=0.0695` | Retain strictly as secondary confirmation feature |
| **`breakout_confirmation`** | `UNDERPERFORMING` | `-0.86%` net, Sharpe `0.07`, `MaxDD 38.82%`, `p=0.399` | **Do Not Trade** — `₹408k` cost/slippage destroys gross breakouts |
| **`mean_reversion`** | `UNDERPERFORMING` | `-8.29%` net, Sharpe `-0.27`, `MaxDD 21.46%`, `p=0.7635` | **Do Not Trade** — negative pre-cost & post-cost expectancy |

---

## 2. Production & Capital Safety Verdict

- **Paper Trading Validation of `longer_horizon_swing`**: **GO** (Paper-Only Forward Tracking; deploy in paper desk to measure live unrealized decay in real-time daily NSE sessions without backtest survivorship artifacts).
- **Real-Money Execution (`ALLOW_LIVE_EXECUTION`)**: **NO-GO (REMAINS LOCKED `FALSE`)**.
  - **Reasons**:
    1. All 43 test equities are 2026 NSE survivors (delisted stocks excluded), inflating absolute long-side CAGRs relative to true historical survivorship-free cohorts (`EW_UNIVERSE = +177.10%`).
    2. Fold 4 (`2025-12` → `2026-12`) turned mildly negative (`-₹12,319`) even on `longer_horizon_swing`, showing sensitivity to cyclical sideways markets.
    3. Public Yahoo Finance delayed data lacks real-time tick feeds and licensed derivatives OI/VIX streams.

---

## 3. Recommended Phase 12 Scope

1. **Real-Time / Point-in-Time Constituent Archive**: Ingest historical NSE index constituent additions/deletions to eliminate survivorship bias cleanly.
2. **Forward Live Paper Ledger Shadow Test (`longer_horizon_swing` vs `NIFTY50_PASSIVE`)**: Run the `longer_horizon_swing` signal pipeline in daily automated paper mode over `60–90` real trading sessions, grading outcomes via immutable `PredictionLedger` + `PredictionOutcome`.
3. **Drawdown Cap Overlay on `momentum_continuation`**: Test coupling `momentum_continuation` (`+147.53%`, `Sharpe 1.22`) with dynamic cash scaling (`0.5x` allocation when `NIFTY50 < SMA100`) to test whether `MaxDD` drops cleanly below `15%`.
