"""Phase 12: Strictly Causal Execution Engine, Intrabar Conservative Rules & Purged Nested Walk-Forward."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Dict, List, Literal, Optional, Tuple

import numpy as np
import pandas as pd

from app.indicators.engine import compute_indicators
from app.indicators.features import FEATURE_COLUMNS, build_feature_matrix
from app.market_data.calendar import is_market_holiday
from app.ml.xgboost_model import GradientBoostingPredictor
from app.quant.regime import CausalGaussianHMM
from app.quant.research.costs import LIQUIDITY_SPREAD_IMPACT_MAP, IndianSegmentCostConfig
from app.quant.research.strategies import ExitMode, STRATEGY_SPECS, _entry_score_for_strategy
from app.quant.research.validation import compute_comprehensive_metrics


@dataclass
class CausalExecutionConfig:
    slippage_multiplier: float = 1.0
    spread_multiplier: float = 1.0
    max_participation_rate: float = 0.05
    enforce_next_bar_open: bool = True
    enforce_conservative_gap_stops: bool = True
    enforce_stop_before_target: bool = True
    enforce_prior_bar_trailing: bool = True
    enforce_zero_vol_block: bool = True
    enforce_circuit_limit_pct: float = 0.195
    enforce_holiday_check: bool = True
    reject_stale_data: bool = True
    enable_partial_fills: bool = True
    delay_entry_bars: int = 0


def _compute_stressed_leg_cost(
    trade_value_inr: float,
    side: Literal["BUY", "SELL"],
    cfg: IndianSegmentCostConfig,
    cap_tier: str,
    participation_rate: float,
    slip_mult: float,
    spread_mult: float,
) -> Dict[str, float]:
    if trade_value_inr <= 0:
        return {"brokerage_inr": 0.0, "statutory_inr": 0.0, "slippage_inr": 0.0, "slippage_bps": 0.0}

    liq = LIQUIDITY_SPREAD_IMPACT_MAP.get(cap_tier, LIQUIDITY_SPREAD_IMPACT_MAP["NIFTY 50"])
    brokerage = min(cfg.brokerage_cap_inr, trade_value_inr * cfg.brokerage_pct) if cfg.brokerage_cap_inr > 0 else 0.0
    stt = trade_value_inr * (cfg.stt_buy_pct if side == "BUY" else cfg.stt_sell_pct)
    exch = trade_value_inr * cfg.exchange_txn_pct
    sebi = trade_value_inr * cfg.sebi_fee_pct
    stamp = trade_value_inr * cfg.stamp_duty_buy_pct if side == "BUY" else 0.0
    gst = (brokerage + exch + sebi) * cfg.gst_pct
    dp = cfg.dp_charge_per_sell_inr if (side == "SELL" and cfg.segment == "DELIVERY") else 0.0

    half_spread = (liq["spread_bps"] * spread_mult) / 2.0
    impact = liq["impact_coeff_bps"] * math.sqrt(max(0.0001, min(1.0, participation_rate)))
    slip_bps = (liq["base_slippage_bps"] * slip_mult) + half_spread + (impact * slip_mult)
    slip_inr = trade_value_inr * (slip_bps / 10000.0)
    statutory = stt + exch + sebi + stamp + gst + dp
    return {
        "brokerage_inr": round(brokerage, 2),
        "statutory_inr": round(statutory, 2),
        "slippage_inr": round(slip_inr, 2),
        "slippage_bps": round(slip_bps, 2),
    }


def prepare_causal_symbol_frame(
    df: pd.DataFrame,
    nifty_close_by_date: Dict,
    dev_cutoff_date,
    purge_bars: int = 20,
) -> pd.DataFrame:
    """Strictly isolate scaler/HMM/ML training to observations whose full label matures <= dev_cutoff_date."""
    ind = compute_indicators(df).copy()
    close = ind["close"].astype(float)
    ind["prev_close"] = close.shift(1).fillna(close)
    ind["ret_1d"] = close.pct_change().fillna(0.0)
    ind["ret_5d"] = close.pct_change(5).fillna(0.0)
    ind["ret_20d"] = close.pct_change(20).fillna(0.0)
    ind["ret_60d"] = close.pct_change(60).fillna(0.0)
    ind["high_20_prev"] = ind["high"].shift(1).rolling(20, min_periods=15).max()
    ind["bb_width"] = (ind["bb_upper"] - ind["bb_lower"]) / ind["sma_20"].replace(0.0, np.nan)
    ind["bb_pctb"] = (close - ind["bb_lower"]) / (ind["bb_upper"] - ind["bb_lower"]).replace(0.0, np.nan)
    ind["bb_width_q30"] = ind["bb_width"].expanding(min_periods=60).quantile(0.30)
    ind["sma_100_slope"] = ind["sma_100"] - ind["sma_100"].shift(10)
    ind["ewma_vol_pct"] = ind["ret_1d"].ewm(alpha=0.06, adjust=False).std().fillna(0.015) * math.sqrt(252.0) * 100.0

    if nifty_close_by_date:
        n_series = ind["timestamp"].map(nifty_close_by_date).ffill()
        ind["rs_20d"] = ind["ret_20d"] - n_series.pct_change(20).fillna(0.0)
    else:
        ind["rs_20d"] = 0.0

    # Strictly fit regime HMM and quantile scalers ONLY on prefix <= dev_cutoff_date (eliminates short-history leakage)
    dev_mask = ind["timestamp"] <= dev_cutoff_date
    fit_end = int(dev_mask.sum()) - max(0, purge_bars)
    if fit_end >= 60:
        vol_20 = ind["hist_volatility_20"].fillna(ind["ewma_vol_pct"]).astype(float)
        adx = ind["trend_strength"].fillna(20.0).astype(float)
        vol_med = float(vol_20.iloc[:fit_end].median())
        vol_std = max(float(vol_20.iloc[:fit_end].std()), 1.0)
        obs = np.column_stack([ind["ret_5d"].values, (vol_20.values - vol_med) / vol_std, (adx.values - 25.0) / 15.0])
        hmm = CausalGaussianHMM(n_states=3).fit(obs[:fit_end])
        probs = hmm.filter_probabilities(obs)

        # Fixed causal percentiles from dev prefix only (frozen before OOS!)
        q75 = max(float(vol_20.iloc[:fit_end].quantile(0.75)), 20.0)
        q25 = min(float(vol_20.iloc[:fit_end].quantile(0.25)), 13.5)
        prim, vreg = [], []
        for i in range(len(ind)):
            c_i = float(close.iloc[i])
            s20, s50 = ind["sma_20"].iloc[i], ind["sma_50"].iloc[i]
            r20 = float(ind["ret_20d"].iloc[i] * 100.0)
            v20 = float(vol_20.iloc[i])
            ma_bull = pd.notna(s20) and pd.notna(s50) and (c_i > s20 > s50)
            ma_bear = pd.notna(s20) and pd.notna(s50) and (c_i < s20 < s50)
            if (ma_bull and r20 > 1.5) or (probs[i, 2] > 0.62 and r20 > 0.5):
                prim.append("STRONG_BULLISH")
            elif (ma_bear and r20 < -1.5) or (probs[i, 0] > 0.62 and r20 < -0.5):
                prim.append("STRONG_BEARISH")
            else:
                prim.append("SIDEWAYS")
            vreg.append("HIGH_VOLATILITY" if v20 >= q75 else ("LOW_VOLATILITY" if v20 <= q25 else "NORMAL_VOLATILITY"))
        ind["primary_regime"] = prim
        ind["vol_regime"] = vreg
        ind["regime"] = [f"{p}_{v}" for p, v in zip(prim, vreg)]
    else:
        ind["primary_regime"] = "SIDEWAYS"
        ind["vol_regime"] = "NORMAL_VOLATILITY"
        ind["regime"] = "SIDEWAYS_NORMAL_VOLATILITY"

    # Strictly purged 15-bar ML fit: NO target label in training row may mature past dev_cutoff_date
    ind["ml_prob_15d"] = 0.5
    try:
        feat_df, y_dir, y_ret = build_feature_matrix(df, horizon_bars=15, include_targets=True)
        feat_dates = feat_df["timestamp"]
        # Purge: only include rows whose timestamp <= dev_cutoff_date AND at least purge_bars (>=15) before dev_cutoff_date
        valid_train_mask = feat_dates <= dev_cutoff_date
        train_indices = feat_df.index[valid_train_mask]
        if len(train_indices) > purge_bars + 100:
            purged_train_idx = train_indices[:-purge_bars] if purge_bars > 0 else train_indices
            mdl = GradientBoostingPredictor(FEATURE_COLUMNS)
            mdl.fit(feat_df.loc[purged_train_idx], y_dir.loc[purged_train_idx], y_ret.loc[purged_train_idx])
            feat_inf, _, _ = build_feature_matrix(df, horizon_bars=15, include_targets=False)
            probs_ml, _ = mdl.predict(feat_inf)
            prob_by_ts = dict(zip(feat_inf["timestamp"].tolist(), probs_ml.tolist()))
            ind["ml_prob_15d"] = ind["timestamp"].map(prob_by_ts).fillna(0.5)
    except Exception:
        pass

    return ind


def run_causal_simulation(
    strategy_name: str,
    universe_frames: Dict[str, tuple[str, str, str, pd.DataFrame]],
    start_date,
    end_date,
    holding_days: Optional[int] = None,
    exit_mode: Optional[ExitMode] = None,
    atr_stop_mult: float = 2.6,
    segment_cfg: Optional[IndianSegmentCostConfig] = None,
    exec_cfg: Optional[CausalExecutionConfig] = None,
    max_positions: int = 5,
    benchmark_return_pct: float = 0.0,
) -> Tuple[dict, List[dict]]:
    """Deterministic causal OHLCV execution simulator eliminating all lookahead & gap biases."""
    spec = STRATEGY_SPECS[strategy_name]
    hold_days = holding_days or spec.default_holding_days
    ex_mode = exit_mode or spec.default_exit_mode
    cost_cfg = segment_cfg or IndianSegmentCostConfig.delivery_standard()
    ex_cfg = exec_cfg or CausalExecutionConfig()

    all_dates = sorted(
        {d for _, _, _, df in universe_frames.values() for d in df["timestamp"].tolist() if start_date <= d <= end_date}
    )
    if len(all_dates) < 2:
        empty_m = compute_comprehensive_metrics([], [], initial_capital=1_000_000.0)
        return {**empty_m, "strategy_name": strategy_name, "category": spec.category, "selection_status": "Invalidated", "equity_curve": [], "diagnostics": {}}, []

    by_sym_date: Dict[str, Dict] = {}
    by_sym_idx: Dict[str, Dict] = {}
    recs_by_sym: Dict[str, List[dict]] = {}
    for sym, (_, _, _, df) in universe_frames.items():
        recs = df.to_dict("records")
        recs_by_sym[sym] = recs
        by_sym_date[sym] = {
            r["timestamp"]: r
            for r in recs
            if start_date <= r["timestamp"] <= end_date
        }
        by_sym_idx[sym] = {
            r["timestamp"]: i
            for i, r in enumerate(recs)
            if start_date <= r["timestamp"] <= end_date
        }

    init_cap = 1_000_000.0
    cash = init_cap
    positions: Dict[str, dict] = {}
    pending_entries: List[tuple[str, str, str, float, str]] = []
    delay_queue: List[List[tuple[str, str, str, float, str]]] = []
    trades: List[dict] = []
    equity_curve: List[dict] = []
    total_signals = 0
    active_days = 0

    diag = {
        "partial_fills": 0,
        "zero_vol_blocks": 0,
        "holiday_skips": 0,
        "circuit_limit_blocks": 0,
        "stale_blocks": 0,
        "gap_down_sl_events": 0,
        "gap_down_extra_loss_inr": 0.0,
        "gap_up_target_events": 0,
        "same_bar_collision_stops": 0,
        "missing_bar_skips": 0,
    }

    for cur_dt in all_dates:
        # Holiday check
        if ex_cfg.enforce_holiday_check and is_market_holiday(cur_dt.date(), "NSE"):
            diag["holiday_skips"] += 1
            eq_end = cash + sum(p["last_px"] * p["qty"] for p in positions.values())
            equity_curve.append({"date": cur_dt.date().isoformat(), "equity": round(eq_end, 2)})
            continue

        # 1. Execute queued signal entries STRICTLY at today's OPEN (next bar after confirmed signal)
        if ex_cfg.delay_entry_bars > 0:
            active_batch = delay_queue.pop(0) if len(delay_queue) > ex_cfg.delay_entry_bars else []
            pending_entries = active_batch
        if pending_entries and len(positions) < max_positions:
            eq_now = cash + sum(p["last_px"] * p["qty"] for p in positions.values())
            for sym, sec, cap_tier, atr_sig, reg_sig in pending_entries:
                if len(positions) >= max_positions or sym in positions:
                    continue
                row = by_sym_date[sym].get(cur_dt)
                if row is None:
                    diag["missing_bar_skips"] += 1
                    continue
                if ex_cfg.reject_stale_data and str(row.get("data_freshness", "DELAYED")) in ("STALE", "UNAVAILABLE"):
                    diag["stale_blocks"] += 1
                    continue

                vol = int(row["volume"] or 0)
                if ex_cfg.enforce_zero_vol_block and vol <= 0:
                    diag["zero_vol_blocks"] += 1
                    continue

                entry_ref = float(row["open"]) if ex_cfg.enforce_next_bar_open else float(row["close"])
                prev_c = float(row.get("prev_close", entry_ref))
                if prev_c > 0 and abs(entry_ref - prev_c) / prev_c >= ex_cfg.enforce_circuit_limit_pct:
                    diag["circuit_limit_blocks"] += 1
                    continue
                if entry_ref <= 0:
                    continue

                alloc = min(cash * 0.96, eq_now / max_positions)
                target_qty = int(alloc // (entry_ref * 1.01))
                if target_qty <= 0:
                    continue

                if ex_cfg.enable_partial_fills and vol > 0:
                    max_liq_qty = max(0, int(math.floor(vol * ex_cfg.max_participation_rate)))
                    if max_liq_qty == 0:
                        diag["zero_vol_blocks"] += 1
                        continue
                    fill_qty = min(target_qty, max_liq_qty)
                    if fill_qty < target_qty:
                        diag["partial_fills"] += 1
                else:
                    fill_qty = target_qty

                leg = _compute_stressed_leg_cost(
                    entry_ref * fill_qty,
                    "BUY",
                    cost_cfg,
                    cap_tier,
                    fill_qty / max(1, vol),
                    ex_cfg.slippage_multiplier,
                    ex_cfg.spread_multiplier,
                )
                eff_entry = round(entry_ref * (1.0 + (leg["slippage_bps"] / 10000.0)), 2)
                debit = eff_entry * fill_qty + leg["brokerage_inr"] + leg["statutory_inr"]
                if debit > cash:
                    continue

                cash -= debit
                stop_dist = max(atr_sig * atr_stop_mult, eff_entry * 0.02)
                positions[sym] = {
                    "qty": fill_qty,
                    "orig_qty": fill_qty,
                    "entry_ref": entry_ref,
                    "entry_px": eff_entry,
                    "entry_brok": leg["brokerage_inr"],
                    "entry_stat": leg["statutory_inr"],
                    "entry_slip": abs(eff_entry - entry_ref) * fill_qty,
                    "entry_date": cur_dt.date().isoformat(),
                    "last_px": float(row["close"]),
                    "max_high": float(row["open"]),  # only seen up to entry open
                    "min_low": float(row["open"]),
                    "sl": round(eff_entry - stop_dist, 2),
                    "tgt1": round(eff_entry + 1.8 * stop_dist, 2),
                    "days_held": 0,
                    "partial_taken": False,
                    "part_gross": 0.0,
                    "part_brok": 0.0,
                    "part_stat": 0.0,
                    "part_slip": 0.0,
                    "sector": sec,
                    "cap_tier": cap_tier,
                    "regime": reg_sig,
                }
        pending_entries = []

        # 2. Evaluate exits on held positions using STRICT prior-bar stop & gap rules
        to_close = []
        for sym, pos in list(positions.items()):
            row = by_sym_date[sym].get(cur_dt)
            if row is None:
                diag["missing_bar_skips"] += 1
                continue
            if ex_cfg.reject_stale_data and str(row.get("data_freshness", "DELAYED")) in ("STALE", "UNAVAILABLE"):
                diag["stale_blocks"] += 1
                continue

            vol = int(row["volume"] or 0)
            if ex_cfg.enforce_zero_vol_block and vol <= 0:
                diag["zero_vol_blocks"] += 1
                pos["days_held"] += 1
                continue

            op = float(row["open"])
            h = float(row["high"])
            l = float(row["low"])
            c = float(row["close"])
            prev_c = float(row.get("prev_close", pos["last_px"]))
            if prev_c > 0 and abs(op - prev_c) / prev_c >= ex_cfg.enforce_circuit_limit_pct:
                diag["circuit_limit_blocks"] += 1
                pos["last_px"] = c
                pos["days_held"] += 1
                continue

            atr_val = float(row["atr_14"]) if pd.notna(row["atr_14"]) else c * 0.015
            ewma_vol = float(row["ewma_vol_pct"])
            pos["last_px"] = c
            pos["days_held"] += 1
            pos["min_low"] = min(pos["min_low"], l)

            prior_sl = pos["sl"]

            # 2a. Gap-down open through prior stop -> exits immediately at open (or worse with slippage)
            if ex_cfg.enforce_conservative_gap_stops and op <= prior_sl:
                diag["gap_down_sl_events"] += 1
                diag["gap_down_extra_loss_inr"] += (prior_sl - op) * pos["qty"]
                to_close.append((sym, op, vol, pos["qty"], "STOP_LOSS_GAP"))
                continue

            # 2b. Gap-up open above Target 1
            if ex_mode == "FIXED_ATR_TARGET" and op >= pos["tgt1"]:
                diag["gap_up_target_events"] += 1
                to_close.append((sym, op, vol, pos["qty"], "TARGET_GAP"))
                continue

            # 2c. Conservative Intrabar Check: Stop-Loss BEFORE Partial Booking / Target
            if ex_cfg.enforce_stop_before_target and l <= prior_sl:
                if h >= pos["tgt1"]:
                    diag["same_bar_collision_stops"] += 1
                to_close.append((sym, prior_sl, vol, pos["qty"], "STOP_LOSS"))
                continue

            # 2d. Partial profit booking (safe because neither open nor low hit stop!)
            if ex_mode == "PARTIAL_BOOKING" and not pos["partial_taken"] and pos["qty"] >= 2 and h >= pos["tgt1"]:
                part_qty = pos["qty"] // 2
                sell_ref = op if op >= pos["tgt1"] else pos["tgt1"]
                if op >= pos["tgt1"]:
                    diag["gap_up_target_events"] += 1
                leg = _compute_stressed_leg_cost(
                    sell_ref * part_qty,
                    "SELL",
                    cost_cfg,
                    pos["cap_tier"],
                    part_qty / max(1, vol),
                    ex_cfg.slippage_multiplier,
                    ex_cfg.spread_multiplier,
                )
                eff_sell = round(sell_ref * (1.0 - (leg["slippage_bps"] / 10000.0)), 2)
                cash += eff_sell * part_qty - (leg["brokerage_inr"] + leg["statutory_inr"])
                pos["qty"] -= part_qty
                pos["partial_taken"] = True
                pos["part_gross"] += (sell_ref - pos["entry_ref"]) * part_qty
                pos["part_brok"] += leg["brokerage_inr"]
                pos["part_stat"] += leg["statutory_inr"]
                pos["part_slip"] += abs(sell_ref - eff_sell) * part_qty

            # 2e. Fixed target or trend invalidation or time exit at EOD
            if ex_mode == "FIXED_ATR_TARGET" and h >= pos["tgt1"]:
                to_close.append((sym, pos["tgt1"], vol, pos["qty"], "TARGET"))
                continue
            elif ex_mode == "TREND_INVALIDATION" and pos["days_held"] >= 3 and pd.notna(row["ema_20"]) and c < float(row["ema_20"]):
                to_close.append((sym, c, vol, pos["qty"], "TREND_INVALIDATION"))
                continue
            elif pos["days_held"] >= hold_days:
                to_close.append((sym, c, vol, pos["qty"], "TIME_EXIT"))
                continue

            # 2f. EOD Update of trailing stop ONLY for NEXT bar (never used on current bar's low!)
            pos["max_high"] = max(pos["max_high"], h)
            if ex_mode in ("ATR_TRAILING", "VOL_SCALED_TRAIL", "PARTIAL_BOOKING"):
                mult = atr_stop_mult
                if ex_mode == "VOL_SCALED_TRAIL":
                    mult *= max(0.85, min(1.40, ewma_vol / 22.0))
                new_trail = round(pos["max_high"] - mult * atr_val, 2)
                if pos["partial_taken"]:
                    new_trail = max(new_trail, pos["entry_px"])
                pos["sl"] = max(pos["sl"], new_trail)

        for sym, exit_ref, vol, rem_qty, reason in to_close:
            pos = positions.pop(sym)
            # Liquidity constraint on exit too (tracks partial fill if large slice)
            fill_qty = rem_qty
            if ex_cfg.enable_partial_fills and vol > 0:
                max_liq = max(1, int(math.floor(vol * ex_cfg.max_participation_rate)))
                if fill_qty > max_liq:
                    diag["partial_fills"] += 1
                    # Put unfilled tail back in position at current price for next bar liquidation
                    leftover = fill_qty - max_liq
                    fill_qty = max_liq
                    positions[sym] = {**pos, "qty": leftover}
            leg = _compute_stressed_leg_cost(
                exit_ref * fill_qty,
                "SELL",
                cost_cfg,
                pos["cap_tier"],
                fill_qty / max(1, vol),
                ex_cfg.slippage_multiplier,
                ex_cfg.spread_multiplier,
            )
            eff_exit = round(max(0.05, exit_ref * (1.0 - (leg["slippage_bps"] / 10000.0))), 2)
            cash += eff_exit * fill_qty - (leg["brokerage_inr"] + leg["statutory_inr"])

            if sym not in positions:
                gross_pnl = (exit_ref - pos["entry_ref"]) * fill_qty + pos["part_gross"]
                brok = pos["entry_brok"] + pos["part_brok"] + leg["brokerage_inr"]
                stat = pos["entry_stat"] + pos["part_stat"] + leg["statutory_inr"]
                slip = pos["entry_slip"] + pos["part_slip"] + abs(exit_ref - eff_exit) * fill_qty
                net_pnl = gross_pnl - brok - stat - slip
                basis = pos["entry_px"] * pos["orig_qty"]
                trades.append(
                    {
                        "symbol": sym,
                        "sector": pos["sector"],
                        "cap_tier": pos["cap_tier"],
                        "regime": pos["regime"],
                        "side": "BUY",
                        "entry_date": pos["entry_date"],
                        "exit_date": cur_dt.date().isoformat(),
                        "holding_days": pos["days_held"],
                        "entry_price": pos["entry_px"],
                        "exit_price": eff_exit,
                        "quantity": pos["orig_qty"],
                        "exit_reason": reason,
                        "gross_pnl_inr": round(gross_pnl, 2),
                        "brokerage_inr": round(brok, 2),
                        "statutory_charges_inr": round(stat, 2),
                        "slippage_inr": round(slip, 2),
                        "net_pnl_inr": round(net_pnl, 2),
                        "net_return_pct": round((net_pnl / basis) * 100.0, 3) if basis > 0 else 0.0,
                        "mfe_pct": round(((pos["max_high"] - pos["entry_ref"]) / pos["entry_ref"]) * 100.0, 2),
                        "mae_pct": round(((pos["min_low"] - pos["entry_ref"]) / pos["entry_ref"]) * 100.0, 2),
                    }
                )
            else:
                # Account partial exit leg into remaining open position
                positions[sym]["part_gross"] += (exit_ref - pos["entry_ref"]) * fill_qty
                positions[sym]["part_brok"] += leg["brokerage_inr"]
                positions[sym]["part_stat"] += leg["statutory_inr"]
                positions[sym]["part_slip"] += abs(exit_ref - eff_exit) * fill_qty

        if positions:
            active_days += 1

        # 3. Generate EOD Signals on COMPLETED bar cur_dt (queued for NEXT-BAR OPEN)
        if len(positions) < max_positions:
            sector_rets: Dict[str, List[float]] = {}
            mom60_list: List[tuple[str, float]] = []
            for sym, (sec, _, _, df) in universe_frames.items():
                r = by_sym_date[sym].get(cur_dt)
                if r is not None:
                    sector_rets.setdefault(sec, []).append(float(r["rs_20d"]))
                    mom60_list.append((sym, float(r["ret_60d"])))

            sec_avg = {s: float(np.mean(v)) for s, v in sector_rets.items() if v}
            top_sectors_today = {s for s, v in sorted(sec_avg.items(), key=lambda x: x[1], reverse=True)[:2] if v > 0.01}
            mom60_list.sort(key=lambda x: x[1])
            mom_rank = {
                s: (1.0 if len(mom60_list) == 1 else i / (len(mom60_list) - 1))
                for i, (s, _) in enumerate(mom60_list)
            }

            cands = []
            for sym, (sec, cap_tier, _, df) in universe_frames.items():
                if sym in positions:
                    continue
                r = by_sym_date[sym].get(cur_dt)
                if r is None:
                    continue
                if ex_cfg.reject_stale_data and str(r.get("data_freshness", "DELAYED")) in ("STALE", "UNAVAILABLE"):
                    continue
                idx = by_sym_idx[sym][cur_dt]
                prev_row = recs_by_sym[sym][idx - 1] if idx > 0 else None
                sc = _entry_score_for_strategy(
                    strategy_name, r, prev_row, top_sectors_today, mom_rank.get(sym, 0.5), sec
                )
                if sc is not None and sc > 0:
                    total_signals += 1
                    atr_v = float(r["atr_14"]) if pd.notna(r["atr_14"]) else float(r["close"]) * 0.015
                    cands.append((sc, sym, sec, cap_tier, atr_v, str(r["regime"])))

            cands.sort(reverse=True, key=lambda x: x[0])
            new_batch = [(sym, sec, cap_tier, atr_v, reg) for _, sym, sec, cap_tier, atr_v, reg in cands[:8]]
            if ex_cfg.delay_entry_bars > 0:
                delay_queue.append(new_batch)
                pending_entries = []
            else:
                pending_entries = new_batch
        elif ex_cfg.delay_entry_bars > 0:
            delay_queue.append([])

        eq_end = cash + sum(p["last_px"] * p["qty"] for p in positions.values())
        equity_curve.append({"date": cur_dt.date().isoformat(), "equity": round(eq_end, 2)})

    step = max(1, len(equity_curve) // 120)
    sampled_eq = equity_curve[::step]
    if equity_curve and sampled_eq[-1] != equity_curve[-1]:
        sampled_eq.append(equity_curve[-1])

    metrics = compute_comprehensive_metrics(
        trades=trades,
        equity_curve=equity_curve,
        initial_capital=init_cap,
        total_signals=total_signals,
        n_oos_days=len(all_dates),
        active_exposure_days=active_days,
    )
    diag["gap_down_extra_loss_inr"] = round(diag["gap_down_extra_loss_inr"], 2)
    status, reason = classify_phase12_strategy(metrics, benchmark_return_pct)

    return {
        **metrics,
        "strategy_name": strategy_name,
        "category": spec.category,
        "horizon_days": hold_days,
        "exit_mode": ex_mode,
        "period_start": all_dates[0].date().isoformat(),
        "period_end": all_dates[-1].date().isoformat(),
        "selection_status": status,
        "selection_reason": reason,
        "benchmark_name": spec.benchmark_name,
        "benchmark_return_pct": round(benchmark_return_pct, 2),
        "excess_return_pct": round(metrics["net_return_pct"] - benchmark_return_pct, 2),
        "equity_curve": sampled_eq,
        "full_equity_curve": equity_curve,
        "diagnostics": diag,
        "execution_config": asdict(ex_cfg),
    }, trades


def run_purged_nested_wf(
    strategy_name: str,
    universe_frames: Dict[str, tuple[str, str, str, pd.DataFrame]],
    all_sorted_dates: List,
    segment_cfg: IndianSegmentCostConfig,
    exec_cfg: CausalExecutionConfig,
    benchmark_return_pct: float,
    purge_embargo_bars: int = 25,
) -> Tuple[dict, List[dict]]:
    """Strict nested chronological walk-forward with explicit purge + embargo barrier before OOS."""
    n_tot = len(all_sorted_dates)
    inner_val_start = all_sorted_dates[int(n_tot * 0.35)]
    dev_end_idx = int(n_tot * 0.60)
    inner_val_end = all_sorted_dates[dev_end_idx - purge_embargo_bars]
    oos_start = all_sorted_dates[dev_end_idx]
    oos_end = all_sorted_dates[-1]

    spec = STRATEGY_SPECS[strategy_name]
    cand_holds = [10, 15, 20] if spec.default_holding_days >= 10 else [5, 10]
    cand_stops = [2.2, 2.8, 3.2]
    cand_exits: List[ExitMode] = list(dict.fromkeys([spec.default_exit_mode, "ATR_TRAILING", "PARTIAL_BOOKING"]))

    sensitivity_grid = []
    best_score = -999.0
    best_params = {"holding_days": spec.default_holding_days, "atr_stop_mult": 2.8, "exit_mode": spec.default_exit_mode}

    for hd in cand_holds:
        for stp in cand_stops:
            for ex in cand_exits:
                res, _ = run_causal_simulation(
                    strategy_name=strategy_name,
                    universe_frames=universe_frames,
                    start_date=inner_val_start,
                    end_date=inner_val_end,
                    holding_days=hd,
                    exit_mode=ex,
                    atr_stop_mult=stp,
                    segment_cfg=segment_cfg,
                    exec_cfg=exec_cfg,
                )
                n_tr = res["sample_size"]
                # Penalize small sample size or excessive drawdown during inner validation
                score = res["sharpe_ratio"] - (0.02 * max(0.0, res["max_drawdown_pct"] - 18.0))
                if n_tr < 12:
                    score -= 2.0
                sensitivity_grid.append(
                    {
                        "holding_days": hd,
                        "atr_stop_mult": stp,
                        "exit_mode": ex,
                        "inner_val_trades": n_tr,
                        "inner_val_net_pct": res["net_return_pct"],
                        "inner_val_sharpe": res["sharpe_ratio"],
                        "inner_val_max_dd_pct": res["max_drawdown_pct"],
                    }
                )
                if score > best_score:
                    best_score = score
                    best_params = {"holding_days": hd, "atr_stop_mult": stp, "exit_mode": ex}

    oos_summary, oos_trades = run_causal_simulation(
        strategy_name=strategy_name,
        universe_frames=universe_frames,
        start_date=oos_start,
        end_date=oos_end,
        holding_days=best_params["holding_days"],
        exit_mode=best_params["exit_mode"],
        atr_stop_mult=best_params["atr_stop_mult"],
        segment_cfg=segment_cfg,
        exec_cfg=exec_cfg,
        benchmark_return_pct=benchmark_return_pct,
    )
    oos_summary["frozen_params"] = {
        **best_params,
        "inner_val_window": f"{inner_val_start.date().isoformat()}..{inner_val_end.date().isoformat()}",
        "purge_embargo_bars": purge_embargo_bars,
        "inner_val_score": round(best_score, 3),
    }
    oos_summary["sensitivity_grid"] = sensitivity_grid
    oos_summary["purge_embargo_bars"] = purge_embargo_bars
    return oos_summary, oos_trades


def classify_phase12_strategy(metrics: dict, benchmark_return_pct: float) -> tuple[str, str]:
    """Phase 8 strict 4-tier classification (never promotes on cumulative return alone)."""
    n = int(metrics["sample_size"])
    net_ret = float(metrics["net_return_pct"])
    sharpe = float(metrics["sharpe_ratio"])
    max_dd = float(metrics["max_drawdown_pct"])
    pf = float(metrics["profit_factor"])
    p_val = float(metrics["bootstrap_p_value"])
    exp = float(metrics["expectancy_per_trade_pct"])
    folds = metrics.get("fold_stability", [])
    pos_folds = sum(1 for f in folds if float(f.get("net_pnl_inr", 0)) > 0)

    if n < 15 or net_ret <= 0.0 or exp <= 0.0 or pf < 1.0:
        return (
            "Invalidated",
            f"Negative or zero net expectancy under strict causal execution (net={net_ret}%, PF={pf}, p={p_val}).",
        )

    if (
        n >= 50
        and net_ret > benchmark_return_pct
        and sharpe >= 0.90
        and max_dd <= 18.0
        and p_val <= 0.02
        and pos_folds >= max(3, len(folds) - 1)
    ):
        return (
            "Candidate for controlled paper trading",
            f"Passes strict causal OOS Sharpe ({sharpe}), MaxDD ({max_dd}%), folds ({pos_folds}/{len(folds)}), p={p_val}; survivorship caveat remains open for paper tracking.",
        )

    return (
        "Research only",
        f"Positive OOS return ({net_ret}%, Sharpe {sharpe}, MaxDD {max_dd}%, folds {pos_folds}/{len(folds)}), but fails strict risk/fold/concentration robustness.",
    )
