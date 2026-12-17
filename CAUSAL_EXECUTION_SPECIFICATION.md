# CAUSAL EXECUTION SPECIFICATION (`phase12_causal_v1`)

**Module:** [backend/app/quant/research/causal_engine.py](file:///Users/javedsayed/Downloads/trade/backend/app/quant/research/causal_engine.py)  
**Test Suite:** [backend/tests/test_phase12_causal_execution.py](file:///Users/javedsayed/Downloads/trade/backend/tests/test_phase12_causal_execution.py)  
**Live Execution Flag:** `ALLOW_LIVE_EXECUTION=false`

---

## 1. Phase 11 Defects Fixed

The Phase 11 independent audit ([PHASE_11_MOMENTUM_INDEPENDENT_AUDIT.md](file:///Users/javedsayed/Downloads/trade/PHASE_11_MOMENTUM_INDEPENDENT_AUDIT.md)) identified four structural execution & validation biases in `strategies.py`:

| Defect ID | Phase 11 Flaw | Phase 12 `causal_engine.py` Fix | Empirical Impact |
| :--- | :--- | :--- | :--- |
| **CE-1** | Same-bar entry/update allowed trailing stop (`high[t] - k*ATR`) to update using `high[t]` before evaluating `low[t]` | `prior_sl` is frozen at start of day `t`; open/low exit checks run **strictly against `prior_sl`**, and `max_high` / `sl` update occurs **only at EOD[t]** for day `t+1` | Eliminates intrabar trailing stop upward ratchet bias |
| **CE-2** | Gap-down opens below `prior_sl` filled optimistically at `prior_sl` instead of market `open[t]` | When `open[t] <= prior_sl`, order closes immediately at `open[t]` (`STOP_LOSS_GAP`) minus stressed slippage | Captures `-22.50 pp` (`₹194,703`) gap loss in momentum; `-8.58 pp` in swing |
| **CE-3** | Ambiguous same-bar `low <= prior_sl` AND `high >= tgt1` could credit partial profit before stop | Explicit conservative rule (`enforce_stop_before_target=True`): `STOP_LOSS` checked **before** `PARTIAL_BOOKING` / `TARGET` | Reconciles `same_bar_collision_stops` cleanly (e.g., `7` in momentum, `17` in sector RS) |
| **CE-4** | `feat_df.reset_index(drop=True)` misaligned integer indices vs `df.loc[...]`, allowing ML training labels to cross `dev_cutoff` | Timestamp-keyed filtering `feat_df["timestamp"] <= dev_cutoff` with explicit `purge_bars=20` and `purge_embargo_bars=25` before inner-val/OOS boundary | Verified bit-for-bit identical causal prefix under `3.5x` future price mutation adversarial test |

---

## 2. Deterministic Bar Lifecycle (`run_causal_simulation`)

For each chronological trading date `cur_dt` in `all_dates`:

1. **NSE Holiday Gate**: If `enforce_holiday_check=True` and `is_market_holiday(cur_dt.date(), "NSE")` returns True, increment `diag["holiday_skips"]`, mark equity flat at prior close, and advance without generating orders or fills.
2. **Step 1 — Next-Bar Open Entries** (`pending_entries` generated at EOD `t-1`):
   - Reject entry if `cur_dt` bar is missing (`missing_bar_skips`), stale (`STALE`/`UNAVAILABLE`), zero volume (`volume <= 0`), or circuit-locked (`|open - prev_close| / prev_close >= 0.195`).
   - Apply partial fill cap: `fill_qty = min(target_qty, floor(volume * max_participation_rate))`.
   - Compute entry fill price `entry_ref = open[t]` adjusted upward by stressed buy slippage (`(base_slip * slip_mult) + (spread * spread_mult / 2) + (impact * sqrt(participation) * slip_mult)`).
   - Set initial `max_high = open[t]`, `min_low = open[t]` (future high/low of day `t` NOT yet incorporated into stops).
3. **Step 2 — Position Exits (Strict Ordering Using `prior_sl` from `t-1`)**:
   - Missing candle on held stock: increment `diag["missing_bar_skips"]`, skip exits until valid bar returns.
   - Stale / zero-vol / `>=19.5%` circuit-limit day: block execution, increment diagnostic counter, carry position.
   - **2a (Gap-Down Stop)**: If `op <= prior_sl` -> close full qty at `op` (`STOP_LOSS_GAP`), record `extra_loss = (prior_sl - op) * qty`.
   - **2b (Fixed Target Gap-Up)**: If `ex_mode == "FIXED_ATR_TARGET"` and `op >= tgt1` -> close at `op` (`TARGET_GAP`).
   - **2c (Conservative Intrabar SL)**: If `l <= prior_sl` -> close at `prior_sl` (`STOP_LOSS`). Note: If `h >= tgt1` on the same bar, increment `same_bar_collision_stops` and still stop out first.
   - **2d (Partial Booking)**: Only reachable if `op > prior_sl` AND `l > prior_sl`. Books 50% at `op` (`TARGET_GAP`) or `tgt1`.
   - **2e (Time / Fixed Target / Trend Exit)**: Evaluated at EOD `close[t]` only after surviving 2a–2d.
   - **2f (EOD Trailing Update)**: Update `max_high = max(max_high, high[t])` and compute `sl` for bar `t+1`.
4. **Step 3 — EOD Signal Generation**:
   - Evaluate cross-sectional ranks and strategy score strictly from EOD `[t]` completed bar and `prev_row = recs[t-1]`, queuing `pending_entries` for `t+1` open.

---

## 3. Purged & Embargoed Nested Walk-Forward (`run_purged_nested_wf`)

- **Total Date Span Split**: `[0% .. 35%]` pre-train prefix; `[35% .. 60% - 25 bars]` inner validation search (`27` `(holding_days, atr_stop_mult, exit_mode)` combos per strategy); `25-bar` **purge + embargo gap** (`inner_val_end = 2022-11-07`, `oos_start = 2022-12-13`); `[60% .. 100%]` **untouched OOS evaluation (`2022-12-13..2026-12-11`)**.
- **Causal ML Prep (`prepare_causal_symbol_frame`)**:
  - HMM regime scaler quantiles (`q75`, `q25`) and 3-state Gaussian HMM parameters fit **only** on `fit_end = count(ts <= dev_cutoff) - 20`.
  - XGBoost/LightGBM 15-bar classifier fits **only** on `feat_df["timestamp"] <= dev_cutoff` excluding last `20` bars (`purge_bars`), guaranteeing zero 15-bar target label touches any bar after `dev_cutoff`.

---

## 4. Independent Adversarial Execution Verification

All 7 deterministic tests in [backend/tests/test_phase12_causal_execution.py](file:///Users/javedsayed/Downloads/trade/backend/tests/test_phase12_causal_execution.py) use isolated `SYNTHETIC_ADVERSARIAL_FIXTURE` candles (never mixed with market DBs) and pass (`7 passed`):

1. `test_next_bar_open_entry_and_overnight_gap_stop`: Verifies EOD[0] signal enters at `open[1]` and overnight gap-down below `prior_sl` fills at `open[2]` (`STOP_LOSS_GAP`), NOT `prior_sl`.
2. `test_same_bar_stop_and_target_collision_takes_conservative_stop`: When `low <= SL` and `high >= TGT1` on the same bar, verifies `STOP_LOSS` wins (`same_bar_collision_stops == 1`, zero partial booking).
3. `test_trailing_stop_not_updated_on_same_bar_high_before_low`: Bar with huge upper wick + deep lower wick tests `low` strictly against `prior_sl`, not against raised trailing stop from same bar's high.
4. `test_holiday_zero_vol_partial_fill_circuit_stale_and_missing_candle`: Tests NSE holiday blocking (2026-01-26 Republic Day), zero-volume candle block, `20%` upper circuit-limit block, `STALE` rejection, and `max_participation_rate` partial fill quantity cap.
5. `test_target_gap_up_and_partial_booking_then_next_bar_stop`: Verifies gap-up open `1100 >= tgt1` books 50% at open, trails EOD high, and gap-down next morning closes remaining 50% at open (`STOP_LOSS_GAP`).
6. `test_missing_candle_skips_cleanly_and_purged_frame_no_future_leak`: Mutates all prices after `dev_cutoff` by `3.5x` and asserts bit-for-bit identical `regime` and `ml_prob_15d` (`atol=1e-12`) across all `181` prefix rows, plus clean `missing_bar_skips` handling on omitted candles.
7. `test_phase12_integrity_api_endpoint`: End-to-end FastAPI test validating `/api/v1/quant/research/phase12-integrity` returns HTTP 200 with `allow_live_execution=False` and persisted `HistoricalConstituent` rows.
