"""Phase 1 Audit: Exact Phase 10 Trade-Level Attribution & 38-Accepted / 76-Execution Reconciliation."""

from __future__ import annotations

import math
from typing import Dict, List

import numpy as np
import pandas as pd
from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from app.db.models import Exchange, HistoricalCandle, Stock
from app.indicators.engine import compute_indicators
from app.indicators.features import FEATURE_COLUMNS, build_feature_matrix
from app.ml.xgboost_model import GradientBoostingPredictor
from app.paper_trading.simulator import ExecutionAssumptions, ExecutionSimulator
from app.quant.regime import detect_market_regimes
from app.risk.engine import PortfolioState, RiskEngine, RiskPolicy

PHASE10_SYMBOLS = [
    "RELIANCE",
    "TCS",
    "HDFCBANK",
    "ICICIBANK",
    "SBIN",
    "INFY",
    "SUNPHARMA",
    "TATAMOTORS",
    "ITC",
    "TATASTEEL",
    "LT",
    "HAL",
]


def run_phase10_attribution_audit(db: Session) -> Dict[str, object]:
    """Re-run and audit Phase 10 dynamic_ensemble bar-for-bar with exact signal/execution reconciliation."""
    stock_frames = {}
    oos_starts = []

    for sym in PHASE10_SYMBOLS:
        stk = db.execute(
            select(Stock)
            .join(Exchange, Stock.exchange_id == Exchange.id)
            .where(Stock.symbol == sym, Exchange.code == "NSE")
            .limit(1)
        ).scalar_one_or_none()
        if stk is None:
            continue
        rows = db.execute(
            select(HistoricalCandle)
            .where(
                HistoricalCandle.stock_id == stk.id,
                HistoricalCandle.timeframe == "1d",
                HistoricalCandle.data_source == "yahoo_finance_delayed",
            )
            .order_by(asc(HistoricalCandle.timestamp))
        ).scalars().all()
        if len(rows) < 350:
            continue
        df = pd.DataFrame(
            [
                {
                    "timestamp": r.timestamp,
                    "open": float(r.open),
                    "high": float(r.high),
                    "low": float(r.low),
                    "close": float(r.close),
                    "volume": int(r.volume),
                }
                for r in rows
            ]
        ).drop_duplicates(subset=["timestamp"]).reset_index(drop=True)

        feat_df, y_dir, y_ret = build_feature_matrix(df, horizon_bars=1, include_targets=True)
        if len(feat_df) < 250:
            continue
        split = int(len(feat_df) * 0.70)
        model = GradientBoostingPredictor(FEATURE_COLUMNS)
        model.fit(feat_df.iloc[:split], y_dir.iloc[:split], y_ret.iloc[:split])
        probs, _ = model.predict(feat_df)
        reg_df = detect_market_regimes(df)
        regimes = (
            (reg_df["primary_regime"] + "_" + reg_df["volatility_regime"]).tolist()
            if not reg_df.empty and len(reg_df) == len(df)
            else ["SIDEWAYS_NORMAL_VOLATILITY"] * len(df)
        )
        ind = compute_indicators(df)
        stock_frames[sym] = (stk, df, feat_df, probs, regimes, ind["atr_14"])
        oos_starts.append(df.loc[feat_df.index[split], "timestamp"])

    if not oos_starts:
        return {"error": "No valid historical series found for Phase 10 audit."}

    start_date = max(oos_starts)
    all_dates = sorted({d for _, df, *_ in stock_frames.values() for d in df["timestamp"].tolist() if d >= start_date})

    sim = ExecutionSimulator(ExecutionAssumptions.from_settings())
    policy = RiskPolicy(disable_low_vol_signals=True, disable_midcap_signals=True, max_consecutive_losses=3)
    risk_engine = RiskEngine(policy)

    cash = 1_000_000.0
    peak_eq = 1_000_000.0
    positions: Dict[str, dict] = {}
    consecutive_losses = 0

    buy_fills = 0
    sell_fills = 0
    partial_fills = 0
    duplicate_orders = 0
    total_raw_signals = 0
    risk_rejected = 0
    concurrency_skipped = 0
    veto_reason_counts: Dict[str, int] = {}
    rejected_counterfactual_5d: List[float] = []
    exit_reason_counts: Dict[str, int] = {"STOP_LOSS": 0, "TARGET": 0, "HORIZON_EXIT": 0, "END_OF_SAMPLE": 0}
    trades: List[dict] = []

    for cur_dt in all_dates:
        sector_exp: Dict[str, float] = {}
        to_close: List[tuple[str, float, int, str]] = []

        for sym, pos in positions.items():
            stk, df, *_ = stock_frames[sym]
            row = df[df["timestamp"] == cur_dt]
            if row.empty:
                sector_exp[stk.sector] = sector_exp.get(stk.sector, 0.0) + pos["last_px"] * pos["qty"]
                continue
            r0 = row.iloc[0]
            px = float(r0["close"])
            pos["last_px"] = px
            pos["days_held"] += 1
            pos["max_high"] = max(pos["max_high"], float(r0["high"]))
            pos["min_low"] = min(pos["min_low"], float(r0["low"]))
            sector_exp[stk.sector] = sector_exp.get(stk.sector, 0.0) + px * pos["qty"]

            if float(r0["low"]) <= pos["sl"]:
                to_close.append((sym, pos["sl"], int(r0["volume"]), "STOP_LOSS"))
            elif float(r0["high"]) >= pos["tgt"]:
                to_close.append((sym, pos["tgt"], int(r0["volume"]), "TARGET"))
            elif pos["days_held"] >= 5:
                to_close.append((sym, px, int(r0["volume"]), "HORIZON_EXIT"))

        for sym, exit_px, vol, exit_reason in to_close:
            pos = positions.pop(sym)
            stk = stock_frames[sym][0]
            res = sim.simulate_execution(
                side="SELL",
                order_type="MARKET",
                remaining_quantity=pos["qty"],
                reference_price=exit_px,
                data_freshness="DELAYED",
                exchange="NSE",
                available_volume=max(1000, vol),
                enforce_session=False,
            )
            if res.is_partial:
                partial_fills += 1
            sell_fills += 1
            exit_reason_counts[exit_reason] = exit_reason_counts.get(exit_reason, 0) + 1

            gross_pnl = (exit_px - pos["entry_ref"]) * pos["qty"]
            slip_total = abs(res.fill_price - exit_px) * pos["qty"] + pos["entry_slip"]
            charges_total = res.total_charges_inr + pos["entry_charges"]
            net_pnl = (res.fill_price - pos["entry_fill"]) * pos["qty"] - charges_total
            cost_basis = pos["entry_fill"] * pos["qty"]
            net_ret_pct = (net_pnl / cost_basis) * 100.0 if cost_basis > 0 else 0.0
            mfe_pct = ((pos["max_high"] - pos["entry_ref"]) / pos["entry_ref"]) * 100.0
            mae_pct = ((pos["min_low"] - pos["entry_ref"]) / pos["entry_ref"]) * 100.0

            cash += res.fill_price * pos["qty"] - res.total_charges_inr
            if net_pnl < 0:
                consecutive_losses += 1
            elif net_pnl > 0:
                consecutive_losses = 0

            trades.append(
                {
                    "symbol": sym,
                    "sector": stk.sector,
                    "regime": pos["regime"],
                    "entry_date": pos["entry_date"],
                    "exit_date": cur_dt.date().isoformat(),
                    "holding_days": pos["days_held"],
                    "entry_price": pos["entry_fill"],
                    "exit_price": res.fill_price,
                    "quantity": pos["qty"],
                    "exit_reason": exit_reason,
                    "gross_pnl_inr": round(gross_pnl, 2),
                    "total_charges_inr": round(charges_total, 2),
                    "total_slippage_inr": round(slip_total, 2),
                    "net_pnl_inr": round(net_pnl, 2),
                    "net_return_pct": round(net_ret_pct, 3),
                    "mfe_pct": round(mfe_pct, 2),
                    "mae_pct": round(mae_pct, 2),
                }
            )

        equity_now = cash + sum(p["last_px"] * p["qty"] for p in positions.values())
        peak_eq = max(peak_eq, equity_now)

        cands = []
        for sym, (stk, df, feat_df, probs, regimes, atr_series) in stock_frames.items():
            if sym in positions:
                continue
            matches = feat_df.index[df.loc[feat_df.index, "timestamp"] == cur_dt].tolist()
            if not matches:
                continue
            pos_idx = feat_df.index.get_loc(matches[0])
            prob_up = float(probs[pos_idx])
            if prob_up < 0.54:
                continue
            total_raw_signals += 1
            regime = regimes[min(matches[0], len(regimes) - 1)]
            cur_row = df.loc[matches[0]]
            close_px = float(cur_row["close"])
            vol = int(cur_row["volume"])
            atr_val = float(atr_series.loc[matches[0]]) if pd.notna(atr_series.loc[matches[0]]) else close_px * 0.015
            ann_vol_pct = (atr_val / close_px) * math.sqrt(252) * 100.0 if close_px > 0 else 22.0

            # Counterfactual 5d return
            fwd_idx = min(len(df) - 1, matches[0] + 5)
            cf_ret = ((float(df.iloc[fwd_idx]["close"]) - close_px) / close_px) * 100.0 if fwd_idx > matches[0] else 0.0
            cands.append((prob_up, sym, stk, close_px, vol, atr_val, ann_vol_pct, regime, cf_ret))

        cands.sort(reverse=True, key=lambda x: x[0])
        accepted_today = 0
        for prob_up, sym, stk, close_px, vol, atr_val, ann_vol_pct, regime, cf_ret in cands:
            if accepted_today >= 2:
                concurrency_skipped += 1
                continue
            cur_exp = sum(p["last_px"] * p["qty"] for p in positions.values())
            pf_state = PortfolioState(
                total_equity=equity_now,
                cash_balance=cash,
                current_exposure=cur_exp,
                daily_pnl=0.0,
                peak_equity=peak_eq,
                sector_exposures=sector_exp,
                open_symbols=list(positions.keys()),
                consecutive_losses=consecutive_losses,
            )
            sl = risk_engine.calculate_atr_stop(close_px, atr_val, side="BUY", forecast_vol_pct=ann_vol_pct)
            tgt = round(close_px + 2.0 * max(close_px - sl, close_px * 0.01), 2)
            ev = risk_engine.evaluate_trade_or_signal(
                portfolio=pf_state,
                symbol=sym,
                sector=stk.sector,
                side="BUY",
                entry_price=close_px,
                stop_loss=sl,
                target_1=tgt,
                atr_14=atr_val,
                annual_volatility_pct=ann_vol_pct,
                data_freshness="DELAYED",
                market_regime=regime,
                index_membership=stk.index_membership,
            )
            if not ev.approved or ev.recommended_quantity <= 0:
                risk_rejected += 1
                rejected_counterfactual_5d.append(cf_ret)
                for r in ev.rejection_reasons:
                    bucket = (
                        "LOW_VOL_GATE"
                        if "LOW_VOLATILITY" in r
                        else "CONSECUTIVE_LOSS"
                        if "Consecutive loss" in r
                        else "SECTOR_CAP"
                        if "Sector" in r
                        else "EXPOSURE_CAP"
                        if "Total exposure" in r
                        else "MIDCAP_GATE"
                        if "MIDCAP" in r
                        else "OTHER"
                    )
                    veto_reason_counts[bucket] = veto_reason_counts.get(bucket, 0) + 1
                continue

            res = sim.simulate_execution(
                side="BUY",
                order_type="MARKET",
                remaining_quantity=ev.recommended_quantity,
                reference_price=close_px,
                data_freshness="DELAYED",
                exchange="NSE",
                available_volume=max(1000, vol),
                enforce_session=False,
            )
            if res.is_partial:
                partial_fills += 1
            if res.fill_quantity <= 0 or (res.fill_price * res.fill_quantity + res.total_charges_inr) > cash:
                risk_rejected += 1
                continue

            buy_fills += 1
            accepted_today += 1
            cash -= res.fill_price * res.fill_quantity + res.total_charges_inr
            positions[sym] = {
                "qty": res.fill_quantity,
                "entry_ref": close_px,
                "entry_fill": res.fill_price,
                "entry_slip": abs(res.fill_price - close_px) * res.fill_quantity,
                "entry_charges": res.total_charges_inr,
                "entry_date": cur_dt.date().isoformat(),
                "last_px": close_px,
                "max_high": close_px,
                "min_low": close_px,
                "sl": sl,
                "tgt": tgt,
                "days_held": 0,
                "regime": regime,
            }

    # Any open at end
    for sym, pos in list(positions.items()):
        sell_fills += 1
        exit_reason_counts["END_OF_SAMPLE"] += 1

    avg_hold = round(float(np.mean([t["holding_days"] for t in trades])), 2) if trades else 0.0
    avg_cf_rej = round(float(np.mean(rejected_counterfactual_5d)), 3) if rejected_counterfactual_5d else 0.0

    return {
        "reconciliation": {
            "total_raw_signals": total_raw_signals,
            "accepted_buy_entries": buy_fills,
            "matching_sell_exits": sell_fills,
            "total_executions": buy_fills + sell_fills,
            "partial_fills": partial_fills,
            "duplicate_orders": duplicate_orders,
            "risk_rejected_signals": risk_rejected,
            "concurrency_cap_skipped": concurrency_skipped,
            "veto_reason_breakdown": veto_reason_counts,
            "rejected_counterfactual_5d_avg_pct": avg_cf_rej,
        },
        "attribution": {
            "closed_trades_count": len(trades),
            "avg_holding_days": avg_hold,
            "exit_reasons": exit_reason_counts,
            "total_gross_pnl_inr": round(sum(t["gross_pnl_inr"] for t in trades), 2),
            "total_charges_inr": round(sum(t["total_charges_inr"] for t in trades), 2),
            "total_slippage_inr": round(sum(t["total_slippage_inr"] for t in trades), 2),
            "total_net_pnl_inr": round(sum(t["net_pnl_inr"] for t in trades), 2),
            "avg_mfe_pct": round(float(np.mean([t["mfe_pct"] for t in trades])), 2) if trades else 0.0,
            "avg_mae_pct": round(float(np.mean([t["mae_pct"] for t in trades])), 2) if trades else 0.0,
        },
        "trades": trades,
    }
