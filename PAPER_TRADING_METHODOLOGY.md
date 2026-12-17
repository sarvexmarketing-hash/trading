# PAPER TRADING METHODOLOGY
## AegisQuant AI — NSE/BSE Simulated Portfolio & Accounting Specification

---

## 1. Purpose & Strict Simulation Boundary

The AegisQuant AI Paper Trading Engine operates **exclusively in simulation mode** (`ALLOW_LIVE_EXECUTION=False`). No real-money broker APIs, exchange memberships, or order routing gateways are connected. All capital figures are denominated in virtual Indian Rupees (`INR`), defaulting to `INR 1,000,000.00`.

---

## 2. Order Lifecycle & State Machine

Every order follows an explicit server-side state machine stored in `paper_orders`:

1. **`OPEN`**: Validated against server-side `RiskEngine`, queued because either:
   - The NSE/BSE exchange session is `CLOSED` / `PRE_OPEN` (when session checks are enabled), OR
   - `LIMIT`, `STOP_LOSS`, or `TARGET` trigger condition has not yet been crossed by market prices.
2. **`PARTIAL`**: Filled up to the maximum participation constraint (`fill_qty < quantity`); remaining shares remain in `OPEN` queue (`remaining_quantity = quantity - filled_quantity`) until subsequent sweeps or cancellation.
3. **`FILLED`**: `remaining_quantity == 0`. Weighted average `filled_price` and cumulative `charges` finalized.
4. **`CANCELLED`**: Explicitly cancelled by the user (`POST /api/v1/paper-trading/orders/{order_id}/cancel`) while `OPEN` or `PARTIAL`. Previously filled partial shares remain in the portfolio.
5. **`REJECTED` / Execution `FAILED`**: Rejected prior to routing if any hard risk rule fails, data freshness is `STALE`/`UNAVAILABLE`, NSE/BSE is on a `HOLIDAY`, or market liquidity (`volume == 0`) fails execution.

**Critical Invariant**: A generated trading signal NEVER creates a fill automatically, and a market order submitted outside active trading hours on real market feeds is never assumed filled immediately.

---

## 3. Position Accounting & P&L Rules

1. **BUY Executions**:
   - `cash_balance -= (fill_price * fill_quantity) + total_charges_inr`
   - `available_margin` mirrors updated unencumbered `cash_balance` (no unauthorized leverage in cash-delivery simulation).
   - New position initializes `avg_entry_price = fill_price`; scale-in updates weighted average cost `((prev_avg * prev_qty) + (fill_price * fill_qty)) / new_qty`.
2. **SELL Executions**:
   - Strictly validates `existing_pos.quantity >= fill_quantity` (no uncovered short-selling in cash delivery equity mode).
   - `cash_balance += (fill_price * fill_quantity) - total_charges_inr`
   - `realized_pnl_inr = ((fill_price - avg_entry_price) * fill_quantity) - total_charges_inr`
   - Updates `portfolio.realized_pnl`, `portfolio.daily_realized_pnl`, and `portfolio.consecutive_losses` (increments on net loss `< 0`, resets to `0` on net profit `> 0`).
3. **Portfolio Snapshots (`portfolio_snapshots`)**:
   - Written on every fill and sweep event, recording `total_equity`, `cash_balance`, `invested_value`, `realized_pnl`, `unrealized_pnl`, `daily_pnl`, `drawdown_pct`, and `exposure_pct`.

---

## 4. Server-Side Risk Enforcement Rules

Risk limits run independently inside `RiskEngine.evaluate_trade_or_signal`:
- **Single Position Cap**: `<= 15.0%` of equity
- **Total Portfolio Exposure Cap**: `<= 80.0%` of equity
- **Sector Concentration Cap**: `<= 35.0%` of equity
- **Max Daily Loss**: `<= 3.0%` of equity
- **Max Drawdown Halt**: `<= 12.0%` from `peak_equity` (plus 50% size throttle above 75% of drawdown cap)
- **Consecutive Loss Guard**: halts new `BUY` entries when `consecutive_losses >= 3`
- **Correlation Exposure Guard**: inspects 30-bar Pearson return correlation against held open positions (`limit <= 3` positions with `corr >= 0.80`)
- **Phase 9 Safety Gates**: active ML/paper `BUY` entries disabled in `LOW_VOLATILITY` regimes and `NIFTY MIDCAP` cohorts until separately validated out-of-sample.
- **Data Quality Gate**: `STALE` or `UNAVAILABLE` snapshots block all signal/order execution unless explicitly overridden for offline synthetic stress tests.

Every veto inserts an immutable record into `risk_events` and emits an `ORDER_REJECTED` (and `DAILY_LOSS_LIMIT` / `PORTFOLIO_DRAWDOWN` if applicable) alert.
