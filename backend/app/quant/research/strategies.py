"""Phase 2, 4, 5: Independent Quantitative Research Strategies, Holding-Period & Nested WF Exit Optimization."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Dict, List, Literal, Optional, Tuple

import numpy as np
import pandas as pd

from app.indicators.engine import compute_indicators
from app.indicators.features import FEATURE_COLUMNS, build_feature_matrix
from app.ml.xgboost_model import GradientBoostingPredictor
from app.quant.regime import detect_market_regimes
from app.quant.research.costs import IndianSegmentCostConfig, compute_leg_cost_breakdown, resolve_cap_tier
from app.quant.research.validation import classify_strategy_selection, compute_comprehensive_metrics

ExitMode = Literal[
    "FIXED_ATR_TARGET",
    "ATR_TRAILING",
    "VOL_SCALED_TRAIL",
    "PARTIAL_BOOKING",
    "TREND_INVALIDATION",
]


@dataclass(frozen=True)
class StrategySpec:
    name: str
    category: str
    default_holding_days: int
    default_exit_mode: ExitMode
    regime_requirement: str
    benchmark_name: str
    description: str


STRATEGY_SPECS: Dict[str, StrategySpec] = {
    "trend_following": StrategySpec(
        name="trend_following",
        category="Trend Following",
        default_holding_days=15,
        default_exit_mode="ATR_TRAILING",
        regime_requirement="NON_BEARISH_TRENDING (close > SMA50 > SMA200, ADX>=20)",
        benchmark_name="NIFTY50_PASSIVE",
        description="Pullback entries inside aligned SMA50>SMA200 trends with trailing ATR protection.",
    ),
    "momentum_continuation": StrategySpec(
        name="momentum_continuation",
        category="Cross-Sectional Momentum",
        default_holding_days=20,
        default_exit_mode="ATR_TRAILING",
        regime_requirement="NON_CRASH (Top-quartile 60d momentum + positive RS vs NIFTY50)",
        benchmark_name="NIFTY50_PASSIVE",
        description="Cross-sectional momentum leader selection held over 20 trading days to amortize STT.",
    ),
    "mean_reversion": StrategySpec(
        name="mean_reversion",
        category="Mean Reversion",
        default_holding_days=5,
        default_exit_mode="FIXED_ATR_TARGET",
        regime_requirement="SIDEWAYS / MEAN_REVERTING (RSI<34 & close > 0.96*SMA200)",
        benchmark_name="NIFTY50_PASSIVE",
        description="Oversold short-term mean reversion inside intact long-term base.",
    ),
    "breakout_confirmation": StrategySpec(
        name="breakout_confirmation",
        category="Breakout Confirmation",
        default_holding_days=10,
        default_exit_mode="PARTIAL_BOOKING",
        regime_requirement="VOL_EXPANSION (20d high breakout + relative volume >= 1.35)",
        benchmark_name="NIFTY50_PASSIVE",
        description="Donchian 20d breakout confirmed by institutional relative volume + partial booking.",
    ),
    "sector_relative_strength": StrategySpec(
        name="sector_relative_strength",
        category="Sector Rotation",
        default_holding_days=15,
        default_exit_mode="VOL_SCALED_TRAIL",
        regime_requirement="TOP_2_SECTORS (Sector RS vs NIFTY50 > +1.5%)",
        benchmark_name="NIFTY50_PASSIVE",
        description="Rotates strictly into leading stocks inside the top-2 NSE sectors by causal 20d RS.",
    ),
    "vol_contraction_expansion": StrategySpec(
        name="vol_contraction_expansion",
        category="Volatility Contraction",
        default_holding_days=10,
        default_exit_mode="ATR_TRAILING",
        regime_requirement="BB_SQUEEZE_EXPANSION (prior bar compressed <30th pct quantile)",
        benchmark_name="NIFTY50_PASSIVE",
        description="Low-volatility Bollinger squeeze expansion with volume thrust confirmation.",
    ),
    "multi_timeframe_confirmation": StrategySpec(
        name="multi_timeframe_confirmation",
        category="Multi-Timeframe",
        default_holding_days=15,
        default_exit_mode="PARTIAL_BOOKING",
        regime_requirement="WEEKLY_DAILY_ALIGNED (EMA50>SMA200 + rising SMA100 + RSI reset)",
        benchmark_name="NIFTY50_PASSIVE",
        description="Weekly structural uptrend confirmed by daily EMA20 & RSI momentum resumption.",
    ),
    "longer_horizon_swing": StrategySpec(
        name="longer_horizon_swing",
        category="ML Longer-Horizon Swing",
        default_holding_days=20,
        default_exit_mode="TREND_INVALIDATION",
        regime_requirement="NON_LOW_VOL (15-bar GradientBoosting P(Up)>=0.56 + SMA100 filter)",
        benchmark_name="NIFTY50_PASSIVE",
        description="Chronological 15d horizon GradientBoosting probability + trend invalidation exit.",
    ),
}


def prepare_symbol_research_frame(
    df: pd.DataFrame,
    nifty_close_by_date: Dict,
    horizon_ml_split_ratio: float = 0.60,
) -> pd.DataFrame:
    """Compute strictly causal indicators, Donchian, BB width quantiles, regimes, and 15d ML probs."""
    ind = compute_indicators(df).copy()
    close = ind["close"].astype(float)
    ind["ret_1d"] = close.pct_change().fillna(0.0)
    ind["ret_5d"] = close.pct_change(5).fillna(0.0)
    ind["ret_20d"] = close.pct_change(20).fillna(0.0)
    ind["ret_60d"] = close.pct_change(60).fillna(0.0)
    ind["high_20_prev"] = ind["high"].shift(1).rolling(20, min_periods=15).max()
    ind["bb_width"] = (ind["bb_upper"] - ind["bb_lower"]) / ind["sma_20"].replace(0.0, np.nan)
    ind["bb_pctb"] = (close - ind["bb_lower"]) / (ind["bb_upper"] - ind["bb_lower"]).replace(0.0, np.nan)
    ind["bb_width_q30"] = ind["bb_width"].expanding(min_periods=60).quantile(0.30)
    ind["sma_100_slope"] = ind["sma_100"] - ind["sma_100"].shift(10)
    ind["ewma_vol_pct"] = (
        ind["ret_1d"].ewm(alpha=0.06, adjust=False).std().fillna(0.015) * math.sqrt(252.0) * 100.0
    )

    # Nifty 20d causal return aligned by date
    if nifty_close_by_date:
        n_series = ind["timestamp"].map(nifty_close_by_date).ffill()
        ind["nifty_ret_20d"] = n_series.pct_change(20).fillna(0.0)
        ind["rs_20d"] = ind["ret_20d"] - ind["nifty_ret_20d"]
    else:
        ind["nifty_ret_20d"] = 0.0
        ind["rs_20d"] = 0.0

    # Causal regimes
    reg_df = detect_market_regimes(df)
    if not reg_df.empty and len(reg_df) == len(ind):
        ind["primary_regime"] = reg_df["primary_regime"].values
        ind["vol_regime"] = reg_df["volatility_regime"].values
        ind["regime"] = (reg_df["primary_regime"] + "_" + reg_df["volatility_regime"]).values
    else:
        ind["primary_regime"] = "SIDEWAYS"
        ind["vol_regime"] = "NORMAL_VOLATILITY"
        ind["regime"] = "SIDEWAYS_NORMAL_VOLATILITY"

    # Strictly causal 15-bar ML predictions trained ONLY on prefix [0 : split]
    ind["ml_prob_15d"] = 0.5
    try:
        feat_df, y_dir, y_ret = build_feature_matrix(df, horizon_bars=15, include_targets=True)
        if len(feat_df) >= 220:
            split = int(len(feat_df) * horizon_ml_split_ratio)
            if split >= 100 and len(feat_df) - split >= 40:
                mdl = GradientBoostingPredictor(FEATURE_COLUMNS)
                mdl.fit(feat_df.iloc[:split], y_dir.iloc[:split], y_ret.iloc[:split])
                probs, _ = mdl.predict(feat_df)
                ind.loc[feat_df.index, "ml_prob_15d"] = probs
    except Exception:
        pass

    return ind


def _entry_score_for_strategy(
    strategy_name: str,
    row: pd.Series,
    prev_row: pd.Series | None,
    top_sectors_today: set[str],
    mom_rank_pct: float,
    sector: str,
) -> Optional[float]:
    """Return strictly causal entry conviction score (>0 to enter) or None."""
    c = float(row["close"])
    o = float(row["open"])
    sma20 = row["sma_20"]
    sma50 = row["sma_50"]
    sma100 = row["sma_100"]
    sma200 = row["sma_200"]
    ema20 = row["ema_20"]
    ema50 = row["ema_50"]
    rsi = row["rsi_14"]
    adx = row["trend_strength"]
    rel_vol = row.get("relative_volume", 1.0)
    reg_p = str(row["primary_regime"])
    vol_r = str(row["vol_regime"])

    if any(pd.isna(x) for x in (sma20, sma50, sma200, rsi)):
        return None

    if strategy_name == "trend_following":
        if reg_p == "STRONG_BEARISH":
            return None
        if c > sma50 > sma200 and ema20 > sma50 and (adx or 0) >= 20.0 and c <= sma20 * 1.03 and row["ret_5d"] > -0.025:
            return float(row["rs_20d"] + 0.02 * ((adx or 20) / 30.0))
        return None

    if strategy_name == "momentum_continuation":
        if reg_p == "STRONG_BEARISH":
            return None
        if mom_rank_pct >= 0.72 and row["ret_60d"] > 0.06 and row["rs_20d"] > 0.01 and c > sma50:
            return float(row["ret_60d"] + row["rs_20d"])
        return None

    if strategy_name == "mean_reversion":
        if c > float(sma200) * 0.96 and (float(rsi) < 34.0 or (pd.notna(row["bb_pctb"]) and float(row["bb_pctb"]) < 0.10)) and row["ret_1d"] < -0.008:
            if reg_p != "STRONG_BEARISH":
                return float((35.0 - float(rsi)) / 35.0)
        return None

    if strategy_name == "breakout_confirmation":
        h20 = row["high_20_prev"]
        if pd.notna(h20) and c > float(h20) and float(rel_vol or 0) >= 1.35 and c > o:
            return float(rel_vol) * 0.1 + float(row["rs_20d"])
        return None

    if strategy_name == "sector_relative_strength":
        if sector in top_sectors_today and row["rs_20d"] > 0.015 and c > sma50:
            return float(row["rs_20d"] + row["ret_20d"] * 0.5)
        return None

    if strategy_name == "vol_contraction_expansion":
        if prev_row is not None and pd.notna(prev_row["bb_width"]) and pd.notna(prev_row["bb_width_q30"]):
            was_squeezed = float(prev_row["bb_width"]) <= float(prev_row["bb_width_q30"]) * 1.05
            if was_squeezed and c > float(sma20) and float(rel_vol or 0) >= 1.25 and c > o:
                return float(rel_vol or 1.25) * 0.1 + float(row["ret_1d"])
        return None

    if strategy_name == "multi_timeframe_confirmation":
        if pd.notna(sma100) and pd.notna(row["sma_100_slope"]) and pd.notna(ema50) and prev_row is not None:
            weekly_up = float(ema50) > float(sma200) and float(row["sma_100_slope"]) > 0
            rsi_cross = float(rsi) >= 50.0 and float(prev_row["rsi_14"] or 50.0) < 52.0
            if weekly_up and c > float(ema20) and rsi_cross:
                return float(row["rs_20d"] + 0.05)
        return None

    if strategy_name == "longer_horizon_swing":
        if vol_r == "LOW_VOLATILITY":
            return None
        prob = float(row["ml_prob_15d"])
        if prob >= 0.555 and pd.notna(sma100) and c > float(sma100):
            return prob + float(row["rs_20d"]) * 0.25
        return None

    return None


def simulate_research_strategy(
    strategy_name: str,
    universe_frames: Dict[str, tuple[str, str, str, pd.DataFrame]],  # sym -> (sector, cap_tier, index_membership, ind_df)
    start_date,
    end_date,
    holding_days: Optional[int] = None,
    exit_mode: Optional[ExitMode] = None,
    atr_stop_mult: float = 2.4,
    segment_cfg: Optional[IndianSegmentCostConfig] = None,
    max_positions: int = 5,
    benchmark_return_pct: float = 0.0,
) -> Tuple[dict, List[dict]]:
    """Run strict chronological daily simulation over [start_date, end_date] with Indian segment costs."""
    spec = STRATEGY_SPECS[strategy_name]
    hold_days = holding_days or spec.default_holding_days
    ex_mode = exit_mode or spec.default_exit_mode
    cost_cfg = segment_cfg or IndianSegmentCostConfig.delivery_standard()

    all_dates = sorted(
        {
            d
            for _, _, _, df in universe_frames.values()
            for d in df["timestamp"].tolist()
            if start_date <= d <= end_date
        }
    )
    if len(all_dates) < 10:
        empty_m = compute_comprehensive_metrics([], [], initial_capital=1_000_000.0)
        return {**empty_m, "strategy_name": strategy_name, "category": spec.category, "selection_status": "DISABLED", "equity_curve": []}, []

    # Pre-index by timestamp for O(1) chronological lookup
    by_sym_date: Dict[str, Dict] = {}
    by_sym_idx: Dict[str, Dict] = {}
    for sym, (_, _, _, df) in universe_frames.items():
        dmap = {}
        imap = {}
        for idx in range(len(df)):
            ts = df.iloc[idx]["timestamp"]
            dmap[ts] = df.iloc[idx]
            imap[ts] = idx
        by_sym_date[sym] = dmap
        by_sym_idx[sym] = imap

    init_cap = 1_000_000.0
    cash = init_cap
    positions: Dict[str, dict] = {}
    trades: List[dict] = []
    equity_curve: List[dict] = []
    total_signals = 0
    active_days = 0

    for cur_dt in all_dates:
        # Step 1: Mark-to-market & evaluate exits on held positions
        to_close: List[tuple[str, float, float, int, str]] = []
        for sym, pos in list(positions.items()):
            row = by_sym_date[sym].get(cur_dt)
            if row is None:
                continue
            c = float(row["close"])
            h = float(row["high"])
            l = float(row["low"])
            vol = int(row["volume"] or 100_000)
            atr_val = float(row["atr_14"]) if pd.notna(row["atr_14"]) else c * 0.015
            ewma_vol = float(row["ewma_vol_pct"])
            pos["last_px"] = c
            pos["days_held"] += 1
            pos["max_high"] = max(pos["max_high"], h)
            pos["min_low"] = min(pos["min_low"], l)

            # Update trailing stop if trailing exit
            if ex_mode in ("ATR_TRAILING", "VOL_SCALED_TRAIL", "PARTIAL_BOOKING"):
                mult = atr_stop_mult
                if ex_mode == "VOL_SCALED_TRAIL":
                    mult *= max(0.85, min(1.40, ewma_vol / 22.0))
                new_trail = round(pos["max_high"] - mult * atr_val, 2)
                if pos["partial_taken"]:
                    new_trail = max(new_trail, pos["entry_px"])
                pos["sl"] = max(pos["sl"], new_trail)

            # Partial booking check (books 50% once Target1 touched, moves SL to breakeven)
            if ex_mode == "PARTIAL_BOOKING" and not pos["partial_taken"] and pos["qty"] >= 2 and h >= pos["tgt1"]:
                part_qty = pos["qty"] // 2
                sell_px = pos["tgt1"]
                val = sell_px * part_qty
                leg = compute_leg_cost_breakdown(val, "SELL", cost_cfg, pos["cap_tier"], part_qty / max(1, vol))
                eff_sell = round(sell_px * (1.0 - (leg["slippage_bps"] / 10000.0)), 2)
                raw_part_gross = (sell_px - pos["entry_ref"]) * part_qty
                cash += eff_sell * part_qty - (leg["brokerage_inr"] + leg["statutory_inr"])
                pos["qty"] -= part_qty
                pos["partial_taken"] = True
                pos["sl"] = max(pos["sl"], pos["entry_px"])
                pos["realized_partial_raw_gross"] += raw_part_gross
                pos["realized_partial_brok"] += leg["brokerage_inr"]
                pos["realized_partial_stat"] += leg["statutory_inr"]
                pos["realized_partial_slip"] += abs(sell_px - eff_sell) * part_qty

            # Full exit triggers
            exit_px = None
            reason = None
            if l <= pos["sl"]:
                exit_px = pos["sl"]
                reason = "STOP_LOSS"
            elif ex_mode == "FIXED_ATR_TARGET" and h >= pos["tgt1"]:
                exit_px = pos["tgt1"]
                reason = "TARGET"
            elif ex_mode == "TREND_INVALIDATION" and pos["days_held"] >= 3 and pd.notna(row["ema_20"]) and c < float(row["ema_20"]):
                exit_px = c
                reason = "TREND_INVALIDATION"
            elif pos["days_held"] >= hold_days:
                exit_px = c
                reason = "TIME_EXIT"

            if exit_px is not None and reason is not None:
                to_close.append((sym, exit_px, vol, pos["qty"], reason))

        for sym, exit_px, vol, rem_qty, reason in to_close:
            pos = positions.pop(sym)
            val = exit_px * rem_qty
            leg = compute_leg_cost_breakdown(val, "SELL", cost_cfg, pos["cap_tier"], rem_qty / max(1, vol))
            eff_exit = round(exit_px * (1.0 - (leg["slippage_bps"] / 10000.0)), 2)
            gross_pnl = (exit_px - pos["entry_ref"]) * rem_qty + pos["realized_partial_raw_gross"]
            total_brok = pos["entry_brok"] + pos["realized_partial_brok"] + leg["brokerage_inr"]
            total_stat = pos["entry_stat"] + pos["realized_partial_stat"] + leg["statutory_inr"]
            total_slip = pos["entry_slip"] + pos["realized_partial_slip"] + abs(exit_px - eff_exit) * rem_qty
            cash += eff_exit * rem_qty - (leg["brokerage_inr"] + leg["statutory_inr"])
            net_pnl = gross_pnl - total_brok - total_stat - total_slip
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
                    "brokerage_inr": round(total_brok, 2),
                    "statutory_charges_inr": round(total_stat, 2),
                    "slippage_inr": round(total_slip, 2),
                    "net_pnl_inr": round(net_pnl, 2),
                    "net_return_pct": round((net_pnl / basis) * 100.0, 3) if basis > 0 else 0.0,
                    "mfe_pct": round(((pos["max_high"] - pos["entry_ref"]) / pos["entry_ref"]) * 100.0, 2),
                    "mae_pct": round(((pos["min_low"] - pos["entry_ref"]) / pos["entry_ref"]) * 100.0, 2),
                }
            )

        if positions:
            active_days += 1

        # Step 2: Causal cross-sectional ranking on cur_dt for new entries
        if len(positions) < max_positions:
            # Causal daily sector RS and momentum ranks using only cur_dt values
            sector_rets: Dict[str, List[float]] = {}
            mom60_list: List[tuple[str, float]] = []
            for sym, (sec, _, _, df) in universe_frames.items():
                row = by_sym_date[sym].get(cur_dt)
                if row is not None:
                    sector_rets.setdefault(sec, []).append(float(row["rs_20d"]))
                    mom60_list.append((sym, float(row["ret_60d"])))

            sec_avg = {s: float(np.mean(v)) for s, v in sector_rets.items() if v}
            sorted_secs = sorted(sec_avg.items(), key=lambda x: x[1], reverse=True)
            top_sectors_today = {s for s, v in sorted_secs[:2] if v > 0.01}

            mom60_list.sort(key=lambda x: x[1])
            mom_rank = {s: (i / max(1, len(mom60_list) - 1)) for i, (s, _) in enumerate(mom60_list)}

            cands = []
            for sym, (sec, cap_tier, _, df) in universe_frames.items():
                if sym in positions:
                    continue
                row = by_sym_date[sym].get(cur_dt)
                if row is None:
                    continue
                idx = by_sym_idx[sym][cur_dt]
                prev_row = df.iloc[idx - 1] if idx > 0 else None
                sc = _entry_score_for_strategy(
                    strategy_name, row, prev_row, top_sectors_today, mom_rank.get(sym, 0.5), sec
                )
                if sc is not None and sc > 0:
                    total_signals += 1
                    cands.append((sc, sym, sec, cap_tier, row))

            cands.sort(reverse=True, key=lambda x: x[0])
            equity_now = cash + sum(p["last_px"] * p["qty"] for p in positions.values())
            for sc, sym, sec, cap_tier, row in cands:
                if len(positions) >= max_positions:
                    break
                c = float(row["close"])
                vol = int(row["volume"] or 100_000)
                atr_val = float(row["atr_14"]) if pd.notna(row["atr_14"]) else c * 0.015
                alloc = min(cash * 0.96, equity_now / max_positions)
                qty = int(alloc // (c * 1.005))
                if qty <= 0:
                    continue

                leg = compute_leg_cost_breakdown(c * qty, "BUY", cost_cfg, cap_tier, qty / max(1, vol))
                eff_entry = round(c * (1.0 + (leg["slippage_bps"] / 10000.0)), 2)
                debit = eff_entry * qty + leg["brokerage_inr"] + leg["statutory_inr"]
                if debit > cash:
                    continue

                cash -= debit
                stop_dist = max(atr_val * atr_stop_mult, eff_entry * 0.02)
                sl = round(eff_entry - stop_dist, 2)
                tgt1 = round(eff_entry + 1.8 * stop_dist, 2)
                positions[sym] = {
                    "qty": qty,
                    "orig_qty": qty,
                    "entry_ref": c,
                    "entry_px": eff_entry,
                    "entry_brok": leg["brokerage_inr"],
                    "entry_stat": leg["statutory_inr"],
                    "entry_brok_stat": leg["brokerage_inr"] + leg["statutory_inr"],
                    "entry_slip": abs(eff_entry - c) * qty,
                    "entry_date": cur_dt.date().isoformat(),
                    "last_px": c,
                    "max_high": c,
                    "min_low": c,
                    "sl": sl,
                    "tgt1": tgt1,
                    "days_held": 0,
                    "partial_taken": False,
                    "realized_partial_raw_gross": 0.0,
                    "realized_partial_brok": 0.0,
                    "realized_partial_stat": 0.0,
                    "realized_partial_slip": 0.0,
                    "sector": sec,
                    "cap_tier": cap_tier,
                    "regime": str(row["regime"]),
                }

        eq_end = cash + sum(p["last_px"] * p["qty"] for p in positions.values())
        equity_curve.append({"date": cur_dt.date().isoformat(), "equity": round(eq_end, 2)})

    # Downsample equity curve to max ~120 points for compact persistence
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
    status, reason = classify_strategy_selection(metrics, benchmark_return_pct)

    summary = {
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
    }
    return summary, trades


def nested_walk_forward_optimize(
    strategy_name: str,
    universe_frames: Dict[str, tuple[str, str, str, pd.DataFrame]],
    all_sorted_dates: List,
    segment_cfg: IndianSegmentCostConfig,
    benchmark_return_pct: float,
) -> Tuple[dict, List[dict]]:
    """Phase 5 Nested Chronological Walk-Forward:
    1. Split [0 : 60%] = development window. Inside development, optimize strictly on [40% : 60%] inner validation.
    2. Freeze best (atr_stop_mult, exit_mode, holding_days) on inner validation.
    3. Test ONCE strictly out-of-sample on untouched [60% : 100%]!
    """
    n_tot = len(all_sorted_dates)
    inner_val_start = all_sorted_dates[int(n_tot * 0.35)]
    oos_split_idx = int(n_tot * 0.60)
    inner_val_end = all_sorted_dates[oos_split_idx - 1]
    oos_start = all_sorted_dates[oos_split_idx]
    oos_end = all_sorted_dates[-1]

    spec = STRATEGY_SPECS[strategy_name]
    cand_holds = [spec.default_holding_days]
    if spec.default_holding_days >= 10:
        cand_holds = [10, 15, 20]
    else:
        cand_holds = [3, 5, 10]
    cand_stops = [2.0, 2.6, 3.2]
    cand_exits: List[ExitMode] = [spec.default_exit_mode, "ATR_TRAILING", "PARTIAL_BOOKING"]
    # deduplicate preserving order
    cand_exits = list(dict.fromkeys(cand_exits))

    sensitivity_grid = []
    best_score = -999.0
    best_params = {
        "holding_days": spec.default_holding_days,
        "atr_stop_mult": 2.4,
        "exit_mode": spec.default_exit_mode,
    }

    for hd in cand_holds:
        for stp in cand_stops:
            for ex in cand_exits:
                res, _ = simulate_research_strategy(
                    strategy_name=strategy_name,
                    universe_frames=universe_frames,
                    start_date=inner_val_start,
                    end_date=inner_val_end,
                    holding_days=hd,
                    exit_mode=ex,
                    atr_stop_mult=stp,
                    segment_cfg=segment_cfg,
                )
                n_tr = res["sample_size"]
                # Penalize small sample sizes in inner validation to prevent overfitting
                score = res["sharpe_ratio"] if n_tr >= 8 else (res["sharpe_ratio"] - 2.0)
                sensitivity_grid.append(
                    {
                        "holding_days": hd,
                        "atr_stop_mult": stp,
                        "exit_mode": ex,
                        "inner_val_trades": n_tr,
                        "inner_val_net_pct": res["net_return_pct"],
                        "inner_val_sharpe": res["sharpe_ratio"],
                    }
                )
                if score > best_score:
                    best_score = score
                    best_params = {"holding_days": hd, "atr_stop_mult": stp, "exit_mode": ex}

    # Final single-pass untouched OOS evaluation with frozen inner-validation parameters
    oos_summary, oos_trades = simulate_research_strategy(
        strategy_name=strategy_name,
        universe_frames=universe_frames,
        start_date=oos_start,
        end_date=oos_end,
        holding_days=best_params["holding_days"],
        exit_mode=best_params["exit_mode"],
        atr_stop_mult=best_params["atr_stop_mult"],
        segment_cfg=segment_cfg,
        benchmark_return_pct=benchmark_return_pct,
    )
    oos_summary["frozen_params"] = {
        **best_params,
        "inner_val_window": f"{inner_val_start.date().isoformat()}..{inner_val_end.date().isoformat()}",
        "inner_val_sharpe": round(best_score, 2),
    }
    oos_summary["sensitivity_grid"] = sensitivity_grid
    return oos_summary, oos_trades
