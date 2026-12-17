# PHASE 13 READINESS & GO/NO-GO ASSESSMENT

**Current State:** Phase 12 Quantitative Integrity & Execution Realism Complete  
**Live Capital Trading Status:** **NO-GO (`ALLOW_LIVE_EXECUTION=false` locked)**  
**Promotable Paper-Trading Strategies Today:** **0 / 8** (`6` `Research only`, `2` `Invalidated`)

---

## 1. What Is Verified & Production-Ready

1. **Strictly Causal Execution & Simulation Core** ([causal_engine.py](file:///Users/javedsayed/Downloads/trade/backend/app/quant/research/causal_engine.py)):
   - Eliminated same-bar trailing lookahead, fixed `.reset_index()` causal ML date-mask leakage, enforced `open[t+1]` next-bar entry, gap-down open stops (`min(open, prior_sl)`), conservative SL-before-Target collision logic, holiday/zero-vol/circuit-limit/stale/partial-fill gates, and 25-bar purged nested walk-forward validation.
   - Covered by **7/7 deterministic adversarial tests** ([test_phase12_causal_execution.py](file:///Users/javedsayed/Downloads/trade/backend/tests/test_phase12_causal_execution.py)).
2. **Honest Bias Telemetry & Research Governance UI**:
   - Database tables `historical_constituents` and `strategy_research_runs` (with integrity metadata) + `/api/v1/quant/research/phase12-integrity` + Quant Lab **Research Integrity (P12)** tab expose survivorship warnings, legacy vs causal deltas, ablations, and stress break-even points clearly without disguising negative evidence.

---

## 2. Hard Blockers Before Phase 13 Strategy Promotion or Paper Allocation

1. **No Strategy Demonstrates Net Robust Alpha After Outlier & Fold Controls**:
   - Removing just 3 stocks (`BSE`, `SUZLON`, `MCX`) drops `momentum_continuation` from `+95.59%` to **`+8.55%`** (`p=0.2765`).
   - Removing `F1` (`2023`) drops all remaining years (`2024–2026`, `272` trades) to **`p=0.185`** (negative in both `2025` and `2026`).
   - `longer_horizon_swing` drops to `+19.37%` (`Sharpe 0.34`, `MaxDD 28.07%`, negative `3/4` folds).
   - Passive `EW_UNIVERSE` (`+133.44%`, Sharpe `1.50`, MaxDD `16.33%`) beat every active strategy on risk-adjusted net performance.
2. **Survivorship-Biased Public Data Feed (`SURVIVORSHIP_BIASED_PARTIAL_PIT`)**:
   - `7/9` probed delisted/merged historical constituents (`DHFL`, `RELCAPITAL`, `HDFC`, `LTI`, `MINDTREE`, `INFRATEL`, `PVR`) and `5` renamed/demerged legacy tickers are unavailable in Yahoo Finance.
3. **Intraday & Live Feed Gap**:
   - Currently relying on `yahoo_finance_delayed` daily EOD data (`15m`/`1h` historical depth & L2 bid/ask spread depth unavailable without authorized Indian broker/vendor feed such as Kite Connect / TrueData / NSE historical archives).

---

## 3. Recommended Phase 13 Workplan (Evidence-First Research)

1. **Point-in-Time NSE Bhavcopy + Index Constituent Reconstruction**: Ingest licensed/historical NSE EOD bhavcopies + corporate action split/bonus/merger factors + quarterly NIFTY 50/Next 50/Midcap 100 membership rosters (`effective_from`/`effective_to`), enforcing `apply_point_in_time_gate()` on all simulations.
2. **Regime-Gated Volatility Targeting & Concentration Caps**: Enforce single-stock profit contribution / trailing-beta concentration caps and risk-off cash/bond switching during bear/choppy `F3–F4` market breadth deterioration (`market_breadth < 45%`), re-testing `multi_timeframe_confirmation` (`MaxDD 20.97%`, `p=0.017`) and `momentum_continuation` strictly under causal OOS rules.
3. **Licensed Broker Data & Intraday Liquidity Testing**: Connect authorized Zerodha Kite / Upstox / TrueData feed adapters so spread/queue/intraday open-auction slippage models calibrate against genuine NSE bid-ask prints before reconsidering any controlled paper allocation.
