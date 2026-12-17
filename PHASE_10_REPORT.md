# AEGISQUANT AI — PHASE 10 REPORT
## Institutional-Grade Paper Trading & Portfolio Intelligence

**Execution Safety Status**: `ALLOW_LIVE_EXECUTION=False` (Real-money broker order execution remains permanently disabled).
**Database Status**: Migrated cleanly on PostgreSQL 16 (`dd3a91351220_phase10_paper_trading_ledger_alerts`, tested upgrade → downgrade `-1` → upgrade `head`).

---

## 1. Implementation Summary

Phase 10 upgraded AegisQuant AI from a research dashboard into a persistent, auditable paper-trading simulation system:

1. **Event-Driven Paper Trading Engine (`backend/app/paper_trading/engine.py`)**:
   - Simulated virtual capital accounts in INR (`initial_cash = INR 1,000,000.00`), cash & available margin tracking, `peak_equity`, `daily_realized_pnl`, and `consecutive_losses` tracking.
   - Order types: `MARKET`, `LIMIT`, `STOP_LOSS`, `TARGET`.
   - Full lifecycle (`OPEN` → `PARTIAL` → `FILLED`, `CANCELLED`, `REJECTED`), `POST /paper-trading/orders/{order_id}/cancel`, and `POST /paper-trading/sweep` for matching open orders and automated position Stop-Loss / Target exits.
   - Normalized `PaperExecution`, `PortfolioSnapshot` (equity curve + drawdown series), and `Transaction` ledgers.

2. **Configurable Execution Simulator (`backend/app/paper_trading/simulator.py`)**:
   - Explicitly parameterized microstructure costs (`SIM_SPREAD_BPS=3.0`, `SIM_BASE_SLIPPAGE_BPS=4.0`, `SIM_IMPACT_COEFF_BPS=12.0`, `SIM_MAX_PARTICIPATION_RATE=0.05`, `SIM_ENFORCE_MARKET_SESSION=True`).
   - Enforces exchange calendar/session rules via `get_market_status()` (rejects holidays; queues off-market orders as `OPEN` rather than pretending fills), rejects `STALE` / `UNAVAILABLE` feeds, fails gracefully on zero liquidity, and models Indian delivery brokerage + statutory charges.

3. **Portfolio Risk Management & Phase 9 Safety (`backend/app/risk/engine.py`, `backend/app/signals/generator.py`)**:
   - Enforced server-side across all simulated orders and trading signals: max position % (`15%`), max total exposure % (`80%`), max sector concentration % (`35%`), max daily loss % (`3%`), max drawdown % (`12%`) with 50% size reduction above 75% of drawdown cap, ATR/GARCH volatility scaling, minimum Risk/Reward (`1.5`), **consecutive loss guard** (`max_consecutive_losses=3`), and **rolling 30-bar return correlation guard** (`>= 0.80` cap across `max_correlated_positions=3`).
   - Preserved Phase 9 empirical safety gates: `disable_low_vol_signals=True` and `disable_midcap_signals=True`. All vetoes persist to `RiskEvent`.

4. **Immutable Prediction Event Ledger (`backend/app/ml/ledger.py`)**:
   - Append-only `PredictionLedger` records (`instrument`, `timestamp`, `data_source`, `data_freshness`, `model_version`, `feature_version`, `predicted_direction`, `predicted_return_mid`, `prob_up`, `regime`, `no_trade_status`, `entry_reference_price`) paired with a separate `PredictionOutcome` grading table.
   - Excludes unmatured predictions, computes directional accuracy, Brier score, ECE calibration, MAE/RMSE by `regime`, `sector`, and `model_version`, and triggers `MODEL_DEGRADATION` alerts when recent rolling accuracy drops below 45% or Brier exceeds 0.28 (`n >= 10`).

5. **Strategy Monitoring, Market Data Health & Alerting (`backend/app/paper_trading/strategies.py`, `backend/app/market_data/reliability.py`, `backend/app/alerts/service.py`)**:
   - Tracks `dynamic_ensemble`, `regime_aware`, `sector_rotation`, `volatility_aware`, and `utility_selection` vs `NIFTY50_PASSIVE` and `NAIVE_BUY_HOLD`.
   - Persists `MarketDataHealthLog` and supports all 10 alert categories (`NEW_PAPER_TRADE`, `ORDER_REJECTED`, `STOP_LOSS_HIT`, `TARGET_REACHED`, `DAILY_LOSS_LIMIT`, `PORTFOLIO_DRAWDOWN`, `STALE_MARKET_DATA`, `PROVIDER_OUTAGE`, `MODEL_DEGRADATION`, `RISK_LIMIT_VIOLATION`) gated by `NotificationPreference`.

6. **Institutional Frontend (`frontend/src/app/`)**:
   - Upgraded `/paper-trading` (KPI ribbon, `STOP_LOSS`/`TARGET` ticket, Cancel & Sweep actions, Execution History), `/portfolio` (Equity Curve, Drawdown Chart, Strategy Leaderboard), `/risk` (consecutive losses, regime safety badges, Risk Event Veto Log), `/settings` (consecutive loss, correlation, regime safety toggles), `/models` (Immutable Prediction Ledger & degradation banner), plus `/alerts` and header unread bell.

---

## 2. Genuine NSE Paper-Trading Validation Results

Ran chronological expanding walk-forward simulation via `backend/scripts/run_phase10_simulation.py` against genuine PostgreSQL `yahoo_finance_delayed` daily OHLCV candles across **12 NSE symbols** (`RELIANCE`, `TCS`, `HDFCBANK`, `ICICIBANK`, `SBIN`, `INFY`, `SUNPHARMA`, `TATAMOTORS`, `ITC`, `TATASTEEL`, `LT`, `HAL`; **807 to 3,458 candles per symbol**). Out-of-sample simulation window began `2026-03-18` (`period_label = NSE_REAL_OOS_2026-03-18`), using strict 70%/30% chronological separation and `ExecutionSimulator` costs + `RiskPolicy(disable_low_vol_signals=True, disable_midcap_signals=True, max_consecutive_losses=3)`.

### Benchmarks Over Identical Out-of-Sample Window (`>= 2026-03-18`)
- **`NIFTY50_PASSIVE`**: `+9.02%`
- **`NAIVE_BUY_HOLD` (12-stock equal weight)**: `+6.69%` gross / `+6.39%` net

### Simulated Paper-Trading Strategy Performance (Net of Slippage & Indian Charges)

| Strategy | Signals | Accepted / Rejected | Executions | Win Rate | Profit Factor | Max DD | Sharpe | Sortino | Gross Sum | Net Return | Total Charges | Total Slippage | Final Equity (INR) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `dynamic_ensemble` | 747 | 38 / 220 | 76 | 44.74% | 1.01 | 3.29% | 0.02 | 0.03 | +7.62% | **-1.71%** | ₹8,689.57 | ₹3,436.42 | 982,904.43 |
| `sector_rotation` | 747 | 38 / 220 | 76 | 44.74% | 1.01 | 3.29% | 0.02 | 0.03 | +7.62% | **-1.71%** | ₹8,689.57 | ₹3,436.42 | 982,904.43 |
| `volatility_aware` | 438 | 6 / 202 | 12 | 33.33% | 0.17 | 1.46% | -1.61 | -2.13 | -11.68% | **-1.41%** | ₹1,711.69 | ₹711.03 | 985,925.79 |
| `utility_selection` | 1295 | 72 / 1090 | 144 | 37.50% | 0.48 | 8.62% | -2.48 | -4.00 | -64.89% | **-8.22%** | ₹17,485.85 | ₹7,025.79 | 917,846.86 |
| `regime_aware` | 873 | 101 / 660 | 202 | 38.61% | 0.54 | 9.97% | -2.33 | -3.76 | -65.18% | **-9.60%** | ₹22,622.44 | ₹9,025.98 | 904,049.05 |

### Sector & Regime Observations (`dynamic_ensemble`)
- **Top Sectors (avg net/trade)**: Automobile (`+3.042%`, 4 trades), Infrastructure (`+2.260%`, 2 trades), Metals (`+1.812%`, 3 trades), Defence (`+1.333%`, 4 trades).
- **Lagging Sectors**: Pharma (`-4.407%`, 2 trades), FMCG (`-1.922%`, 1 trade), Energy (`-0.893%`, 4 trades), IT (`-0.834%`, 8 trades), Banking (`-0.605%`, 10 trades).
- **Regime Safety Impact**: `LOW_VOLATILITY` trades were cleanly blocked (`0` entries); `STRONG_BULLISH_HIGH_VOLATILITY` still experienced pullbacks (`-1.641%` avg), while `STRONG_BEARISH` oversold bounces (`+1.435%` to `+1.917%`) fared better than choppy sideways ranges (`SIDEWAYS_NORMAL_VOLATILITY`: `-3.428%`).

### Key Empirical Finding
**Indian delivery transaction costs + slippage dominate high-turnover 1–5 day ML strategies.** While `dynamic_ensemble` produced `+7.62%` summed gross trade returns, 76 fills incurred `INR 8,689.57` in statutory charges + brokerage and `INR 3,436.42` in slippage/impact (`~INR 12,126` total friction), flipping net equity return to `-1.71%` and lagging passive `NIFTY50` (`+9.02%`) by `-10.73` percentage points.

---

## 3. Known Limitations & Unresolved Issues

1. **Short-Horizon Alpha vs Cost Drag**: Delivery STT (`0.1%` both sides = `20 bps`) plus stamp duty/exchange/GST (`~3 bps`) plus market impact/spread (`~7–12 bps` each way) totals `~35–42 bps` per round trip, exceeding average 5-day ML edge (`+0.01%` to `+0.20%`).
2. **Public Delayed Data Only**: Yahoo Finance delayed EOD/15m data lacks L2 order-book depth, real-time tick streams, and licensed NSE derivatives OI/option-chain feeds.
3. **Production Broker Execution**: Permanently disabled (`ALLOW_LIVE_EXECUTION=False`); no NSE exchange broker adapter or live OMS exists.
