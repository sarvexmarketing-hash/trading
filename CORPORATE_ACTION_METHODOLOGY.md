# CORPORATE ACTION METHODOLOGY & DUAL PRICE STORE (PHASE 14)

**Module:** [corporate_actions.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/corporate_actions.py)  
**Tables:** `corporate_actions_ledger`, `raw_adjusted_ohlcv_bars`  
**Version Tag:** `indian_ca_registry_v1`

---

## 1. Point-in-Time Adjustment Rules

1. **Separate Raw & Adjusted Columns**: `raw_adjusted_ohlcv_bars` persists both `raw_open/high/low/close/volume` and `adj_open/high/low/close/volume` alongside `cumulative_factor` (`240` sample bars persisted across `HAL`, `DIXON`, `BSE`, `WIPRO`, `RELIANCE`, `INFY`, `HDFCBANK`, `ETERNAL`, `MOTHERSON`).
2. **Eight Supported Corporate Action Types (`12` Tracked NSE Events)**:
   - `SPLIT`: `HAL` (`2:1`, `2023-09-28`), `DIXON` (`5:1`, `2021-03-18`)
   - `BONUS`: `BSE` (`2:1`, `2022-03-21` & `2025-05-23`), `WIPRO` (`1:1`, `2024-12-03`), `RELIANCE` (`1:1`, `2024-10-28`)
   - `DIVIDEND`: `INFY` (`₹28/sh Final+Special`, `2024-05-31`)
   - `RIGHTS`: `RELIANCE` (`1:15 @ ₹1257`, `2020-05-13`)
   - `MERGER`: `HDFCBANK` (`HDFC Ltd 42:25 reverse merger`, `2023-07-13`)
   - `DEMERGER`: `TATAMOTORS` (`CV/PV transition / TMPV`, `2025-10-01`) — flagged `UNVERIFIED` pending official raw factor
   - `SYMBOL_CHANGE`: `ETERNAL` (`ZOMATO -> ETERNAL`, `2025-03-20`)
   - `ISIN_CHANGE`: `MOTHERSON` (`MOTHERSUMI -> MOTHERSON`, `2022-05-18`)
3. **Anti-Double-Adjustment Guard (`avoid_double_adjustment=True`)**:
   - Because `yahoo_finance_delayed` already applies backward split/bonus adjustments to OHLCV before delivery, applying split ratios a second time would corrupt pre-ex-date returns (`2x`–`5x` error).
   - `apply_pit_corporate_action_adjustments(..., avoid_double_adjustment=True)` checks `action["source_already_adjusted"]`: if `True`, `cumulative_factor` remains `1.0` (`skipped_pre_adjusted=True`); if unadjusted Bhavcopy rows (`source_already_adjusted=False`) are supplied, backward multiplicative price (`price_factor`) and inverse volume (`vol_factor`) adjustments apply strictly for `bar_date < ex_date`. Verified by deterministic unit test `test_corporate_action_adjustment_and_no_double_adjustment`.
4. **Reconciliation Audit Findings on Splits & Jumps**:
   - `run_data_reconciliation` flagged `13` single-session moves `>= 22%` across DB candles (e.g., `CDSL` `2017-07-03` `+49.92%`, `AXISBANK` `2020-03-23` `27.91%`, `SUZLON` `2019-02-05` `24.08%`) and `0` unadjusted `SPLIT_DISCONTINUITY` errors on tracked split/bonus dates, confirming originals remain preserved (`auto_corrected=False`).
