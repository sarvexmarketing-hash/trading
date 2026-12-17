# Backtesting Methodology

## Anti-Leakage & Statistical Integrity Rules

1. **Strict Chronological Train/Test Split**:
   - For ML strategies (`xgboost`, `lstm`, `ensemble`), models are trained exclusively on the initial chronological segment (`[0 : 60%]`) and simulated exclusively on out-of-sample bars (`[60% : end]`).
   - Parameters and thresholds are never optimized on the final out-of-sample test set.
2. **Causal Signal Execution**:
   - Signals computed using indicators at bar `t` close are executed at bar `t + 1` open (`next_bar.open`), preventing same-bar look-ahead bias.
   - Stop-loss and target checks evaluate `next_bar.low <= stop_loss` and `next_bar.high >= target_price` chronologically.
3. **Realistic Indian Market Transaction Cost Model (`IndianCostModel`)**:
   - **Brokerage**: `0.03%` capped at `₹20` per executed order leg.
   - **STT (Securities Transaction Tax)**: `0.10%` on delivery buy & sell turnover.
   - **Exchange Transaction Charge**: `0.00325%` (NSE).
   - **SEBI Turnover Fee**: `0.0001%`.
   - **Stamp Duty**: `0.015%` on buy turnover.
   - **GST**: `18%` on `(brokerage + exchange charges + SEBI fees)`.
   - **Slippage / Impact**: Configurable basis points (default `5 bps`) applied adversely to entry and exit prices.

## Reported Performance Metrics

- Total Return (%) & Compound Annual Growth Rate (CAGR %)
- Win Rate (%), Profit Factor, Average Winning Trade (%), Average Losing Trade (%)
- Maximum Peak-to-Trough Drawdown (%)
- Annualized Sharpe Ratio & Sortino Ratio (downside deviation)
- Number of Trades, Average Holding Bars, Total Transaction + Slippage Costs (INR)
- Bar-by-bar Mark-to-Market Equity Curve
