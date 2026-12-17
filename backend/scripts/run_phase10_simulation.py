"""Chronological Genuine-NSE Paper Trading Simulation & Strategy Validation (Phase 10)."""

from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd
from sqlalchemy import asc, select

import app  # ensure MacOS OpenMP safe import order
from app.db.models import Exchange, HistoricalCandle, Stock
from app.db.session import SessionLocal
from app.indicators.features import FEATURE_COLUMNS, build_feature_matrix
from app.ml.xgboost_model import GradientBoostingPredictor
from app.paper_trading.simulator import ExecutionAssumptions, ExecutionSimulator
from app.paper_trading.strategies import compute_strategy_metrics, upsert_strategy_performance
from app.quant.regime import detect_market_regimes
from app.risk.engine import PortfolioState, RiskEngine, RiskPolicy

# Large-cap & Mid-cap universe across sectors (uses only real yahoo_delayed candles)
SYMBOLS = [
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


def load_real_ohlcv(db, symbol: str) -> tuple[Stock | None, pd.DataFrame]:
    stk = db.execute(
        select(Stock).join(Exchange, Stock.exchange_id == Exchange.id).where(Stock.symbol == symbol, Exchange.code == "NSE").limit(1)
    ).scalar_one_or_none()
    if stk is None:
        return None, pd.DataFrame()
    rows = db.execute(
        select(HistoricalCandle)
        .where(
            HistoricalCandle.stock_id == stk.id,
            HistoricalCandle.timeframe == "1d",
            HistoricalCandle.data_source == "yahoo_finance_delayed",
        )
        .order_by(asc(HistoricalCandle.timestamp))
    ).scalars().all()
    if not rows:
        return stk, pd.DataFrame()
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
    return stk, df


def simulate_strategy(
    strategy_name: str,
    stock_frames: Dict[str, tuple[Stock, pd.DataFrame, pd.DataFrame, np.ndarray, List[str], pd.Series]],
    sim: ExecutionSimulator,
    risk_policy: RiskPolicy,
    start_date,
) -> dict:
    risk_engine = RiskEngine(risk_policy)
    cash = 1_000_000.0
    init_cap = 1_000_000.0
    peak_eq = init_cap
    positions: Dict[str, dict] = {}
    equity_curve: List[float] = [init_cap]
    trade_returns_net: List[float] = []
    trade_returns_gross: List[float] = []
    total_signals = 0
    accepted_signals = 0
    rejected_signals = 0
    executed_trades = 0
    consecutive_losses = 0
    total_charges_paid = 0.0
    total_slippage_cost = 0.0

    regime_stats: Dict[str, List[float]] = {}
    sector_stats: Dict[str, List[float]] = {}

    # Align chronological dates from union of OOS dates
    all_dates = sorted({d for _, df, *_ in stock_frames.values() for d in df["timestamp"].tolist() if d >= start_date})
    if not all_dates:
        return {}

    for cur_dt in all_dates:
        # Mark-to-market & exit checks
        mkt_val = 0.0
        sector_exp: Dict[str, float] = {}
        to_close: List[tuple[str, float, int, str]] = []

        for sym, pos in positions.items():
            stk, df, *_ = stock_frames[sym]
            row = df[df["timestamp"] == cur_dt]
            if row.empty:
                mkt_val += pos["last_px"] * pos["qty"]
                sector_exp[stk.sector] = sector_exp.get(stk.sector, 0.0) + pos["last_px"] * pos["qty"]
                continue
            r0 = row.iloc[0]
            px = float(r0["close"])
            pos["last_px"] = px
            pos["days_held"] += 1
            mkt_val += px * pos["qty"]
            sector_exp[stk.sector] = sector_exp.get(stk.sector, 0.0) + px * pos["qty"]

            if float(r0["low"]) <= pos["sl"]:
                to_close.append((sym, pos["sl"], int(r0["volume"]), "STOP_LOSS"))
            elif float(r0["high"]) >= pos["tgt"]:
                to_close.append((sym, pos["tgt"], int(r0["volume"]), "TARGET"))
            elif pos["days_held"] >= 5:
                to_close.append((sym, px, int(r0["volume"]), "HORIZON_EXIT"))

        for sym, exit_px, vol, exit_type in to_close:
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
            if res.fill_quantity > 0:
                fill_qty = min(res.fill_quantity, pos["qty"])
                gross_pnl = (res.fill_price - pos["entry_px"]) * fill_qty
                gross_ref_pnl = (exit_px - pos["entry_px"]) * fill_qty
                net_pnl = gross_pnl - res.total_charges_inr
                cash += res.fill_price * fill_qty - res.total_charges_inr
                total_charges_paid += res.total_charges_inr
                total_slippage_cost += abs(exit_px - res.fill_price) * fill_qty
                executed_trades += 1
                cost_basis = pos["entry_px"] * fill_qty + pos["entry_charges"]
                net_r = net_pnl / cost_basis if cost_basis > 0 else 0.0
                gross_r = gross_ref_pnl / (pos["entry_px"] * fill_qty) if pos["entry_px"] > 0 else 0.0
                trade_returns_net.append(net_r)
                trade_returns_gross.append(gross_r)
                regime_stats.setdefault(pos["regime"], []).append(net_r)
                sector_stats.setdefault(stk.sector, []).append(net_r)
                if net_pnl < 0:
                    consecutive_losses += 1
                elif net_pnl > 0:
                    consecutive_losses = 0

        # Candidate entry scan for cur_dt
        equity_now = cash + sum(p["last_px"] * p["qty"] for p in positions.values())
        peak_eq = max(peak_eq, equity_now)

        candidates = []
        for sym, (stk, df, feat_df, probs, regimes, atr_series) in stock_frames.items():
            if sym in positions:
                continue
            matches = feat_df.index[df.loc[feat_df.index, "timestamp"] == cur_dt].tolist()
            if not matches:
                continue
            pos_idx = feat_df.index.get_loc(matches[0])
            prob_up = float(probs[pos_idx])
            regime = regimes[min(matches[0], len(regimes) - 1)]
            cur_row = df.loc[matches[0]]
            close_px = float(cur_row["close"])
            vol = int(cur_row["volume"])
            atr_val = float(atr_series.loc[matches[0]]) if pd.notna(atr_series.loc[matches[0]]) else close_px * 0.015
            ann_vol_pct = (atr_val / close_px) * math.sqrt(252) * 100.0 if close_px > 0 else 22.0

            # Strategy signal logic (strictly causal at cur_dt)
            score = prob_up
            if strategy_name == "sector_rotation":
                score = prob_up + 0.03 * float(feat_df.iloc[pos_idx].get("ret_20d", 0.0))
            elif strategy_name == "volatility_aware":
                if ann_vol_pct > 38.0:
                    continue
                score = prob_up
            elif strategy_name == "utility_selection":
                exp_ret = (prob_up - 0.5) * 0.04
                est_cost = 0.0032  # round-trip Indian charges + slippage floor (~32 bps)
                utility = exp_ret - est_cost - 0.15 * (ann_vol_pct / 100.0) * 0.05
                if utility <= 0:
                    total_signals += 1
                    rejected_signals += 1
                    continue
                score = prob_up + utility
            elif strategy_name == "regime_aware":
                if "BEARISH" in regime:
                    total_signals += 1
                    rejected_signals += 1
                    continue

            if prob_up < 0.54:
                continue

            total_signals += 1
            candidates.append((score, sym, stk, close_px, vol, atr_val, ann_vol_pct, regime))

        candidates.sort(reverse=True, key=lambda x: x[0])
        for score, sym, stk, close_px, vol, atr_val, ann_vol_pct, regime in candidates[:2]:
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
            risk_d = max(close_px - sl, close_px * 0.01)
            tgt = round(close_px + 2.0 * risk_d, 2)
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
                market_regime=regime if strategy_name in ("regime_aware", "dynamic_ensemble", "utility_selection") else None,
                index_membership=stk.index_membership,
            )
            if not ev.approved or ev.recommended_quantity <= 0:
                rejected_signals += 1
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
            if res.fill_quantity <= 0 or (res.fill_price * res.fill_quantity + res.total_charges_inr) > cash:
                rejected_signals += 1
                continue

            accepted_signals += 1
            executed_trades += 1
            cash -= res.fill_price * res.fill_quantity + res.total_charges_inr
            total_charges_paid += res.total_charges_inr
            total_slippage_cost += abs(res.fill_price - close_px) * res.fill_quantity
            positions[sym] = {
                "qty": res.fill_quantity,
                "entry_px": res.fill_price,
                "entry_charges": res.total_charges_inr,
                "last_px": close_px,
                "sl": sl,
                "tgt": tgt,
                "days_held": 0,
                "regime": regime,
            }

        end_eq = cash + sum(p["last_px"] * p["qty"] for p in positions.values())
        equity_curve.append(round(end_eq, 2))

    # Liquidate remaining open positions at final OOS bar
    for sym, pos in list(positions.items()):
        cash += pos["last_px"] * pos["qty"]
    equity_curve.append(round(cash, 2))

    metrics = compute_strategy_metrics(trade_returns_net, trade_returns_gross, equity_curve)
    return {
        "strategy_name": strategy_name,
        "total_signals": total_signals,
        "accepted_signals": accepted_signals,
        "rejected_signals": rejected_signals,
        "executed_trades": executed_trades,
        "total_charges_inr": round(total_charges_paid, 2),
        "total_slippage_inr": round(total_slippage_cost, 2),
        "final_equity_inr": round(cash, 2),
        "metrics": metrics,
        "regime_breakdown": {
            k: {"trades": len(v), "avg_net_ret_pct": round(float(np.mean(v)) * 100.0, 3)}
            for k, v in regime_stats.items()
        },
        "sector_breakdown": {
            k: {"trades": len(v), "avg_net_ret_pct": round(float(np.mean(v)) * 100.0, 3)}
            for k, v in sector_stats.items()
        },
    }


def main():
    db = SessionLocal()
    try:
        # Passive NIFTY50 baseline
        nifty_stk, nifty_df = load_real_ohlcv(db, "NIFTY50")
        stock_frames = {}
        oos_start_dates = []

        for sym in SYMBOLS:
            stk, df = load_real_ohlcv(db, sym)
            if stk is None or len(df) < 350:
                continue
            feat_df, y_dir, y_ret = build_feature_matrix(df, horizon_bars=1, include_targets=True)
            if len(feat_df) < 250:
                continue
            split = int(len(feat_df) * 0.70)
            model = GradientBoostingPredictor(FEATURE_COLUMNS)
            model.fit(feat_df.iloc[:split], y_dir.iloc[:split], y_ret.iloc[:split])
            probs, _ = model.predict(feat_df)
            reg_df = detect_market_regimes(df)
            if not reg_df.empty and len(reg_df) == len(df):
                regimes = (reg_df["primary_regime"] + "_" + reg_df["volatility_regime"]).tolist()
            else:
                regimes = ["SIDEWAYS_NORMAL_VOLATILITY"] * len(df)
            from app.indicators.engine import compute_indicators
            ind = compute_indicators(df)
            stock_frames[sym] = (stk, df, feat_df, probs, regimes, ind["atr_14"])
            oos_start_dates.append(df.loc[feat_df.index[split], "timestamp"])

        start_date = max(oos_start_dates)
        # Benchmark passive return over identical OOS period
        bench_ret = 0.0
        if not nifty_df.empty:
            n_oos = nifty_df[nifty_df["timestamp"] >= start_date]
            if len(n_oos) >= 2:
                bench_ret = ((float(n_oos["close"].iloc[-1]) - float(n_oos["close"].iloc[0])) / float(n_oos["close"].iloc[0])) * 100.0

        # Equal-weight naive buy-and-hold over all loaded large-cap symbols
        bh_rets = []
        for sym, (stk, df, *_) in stock_frames.items():
            sub = df[df["timestamp"] >= start_date]
            if len(sub) >= 2:
                bh_rets.append((float(sub["close"].iloc[-1]) - float(sub["close"].iloc[0])) / float(sub["close"].iloc[0]))
        bh_pct = round(float(np.mean(bh_rets)) * 100.0, 2) if bh_rets else 0.0

        sim = ExecutionSimulator(ExecutionAssumptions.from_settings())
        policy = RiskPolicy(
            disable_low_vol_signals=True,
            disable_midcap_signals=True,
            max_consecutive_losses=3,
        )

        period_label = f"NSE_REAL_OOS_{start_date.date().isoformat()}"
        results = {}
        for strat in ("dynamic_ensemble", "regime_aware", "sector_rotation", "volatility_aware", "utility_selection"):
            out = simulate_strategy(strat, stock_frames, sim, policy, start_date)
            results[strat] = out
            upsert_strategy_performance(
                db=db,
                strategy_name=strat,
                period_label=period_label,
                total_signals=out["total_signals"],
                accepted_signals=out["accepted_signals"],
                rejected_signals=out["rejected_signals"],
                executed_trades=out["executed_trades"],
                metrics=out["metrics"],
                benchmark_name="NIFTY50_PASSIVE",
                benchmark_return_pct=bench_ret,
            )

        upsert_strategy_performance(
            db=db,
            strategy_name="NAIVE_BUY_HOLD",
            period_label=period_label,
            total_signals=len(stock_frames),
            accepted_signals=len(stock_frames),
            rejected_signals=0,
            executed_trades=len(stock_frames),
            metrics={
                "win_rate_pct": round(sum(1 for r in bh_rets if r > 0) / max(1, len(bh_rets)) * 100.0, 2),
                "avg_pnl_pct": bh_pct,
                "profit_factor": 1.0,
                "max_drawdown_pct": 0.0,
                "sharpe_ratio": 0.0,
                "sortino_ratio": 0.0,
                "gross_return_pct": bh_pct,
                "net_return_pct": round(bh_pct - 0.30, 2),
            },
            benchmark_name="NIFTY50_PASSIVE",
            benchmark_return_pct=bench_ret,
        )

        report = {
            "period_label": period_label,
            "symbols_used": list(stock_frames.keys()),
            "nifty50_passive_return_pct": round(bench_ret, 2),
            "naive_buy_hold_gross_pct": bh_pct,
            "strategies": results,
        }
        Path("/tmp/phase10_simulation_results.json").write_text(json.dumps(report, indent=2))
        print(json.dumps(report, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()
