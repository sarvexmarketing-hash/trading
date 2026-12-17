"""Phase 11 Master Quantitative Research Runner (Audit + 8 Strategies + Holding Sweep + Cap Tiers)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

import numpy as np
import pandas as pd
from sqlalchemy import asc, delete, select

import app  # OpenMP safe import order
from app.db.models import Exchange, HistoricalCandle, ResearchTradeAttribution, Stock, StrategyResearchRun
from app.db.session import SessionLocal
from app.quant.research.costs import IndianSegmentCostConfig, compute_cost_attribution_matrix, resolve_cap_tier
from app.quant.research.phase10_audit import run_phase10_attribution_audit
from app.quant.research.strategies import (
    STRATEGY_SPECS,
    nested_walk_forward_optimize,
    prepare_symbol_research_frame,
    simulate_research_strategy,
)


def load_real_universe(db, min_bars: int = 1200):
    nifty_stk = db.execute(
        select(Stock).join(Exchange, Stock.exchange_id == Exchange.id).where(Stock.symbol == "NIFTY50", Exchange.code == "NSE")
    ).scalar_one_or_none()
    nifty_close_map = {}
    nifty_df = pd.DataFrame()
    if nifty_stk:
        nrows = db.execute(
            select(HistoricalCandle)
            .where(HistoricalCandle.stock_id == nifty_stk.id, HistoricalCandle.timeframe == "1d", HistoricalCandle.data_source == "yahoo_finance_delayed")
            .order_by(asc(HistoricalCandle.timestamp))
        ).scalars().all()
        nifty_df = pd.DataFrame([{"timestamp": r.timestamp, "close": float(r.close)} for r in nrows]).drop_duplicates("timestamp")
        nifty_close_map = dict(zip(nifty_df["timestamp"], nifty_df["close"]))

    eq_rows = db.execute(
        select(Stock)
        .join(Exchange, Stock.exchange_id == Exchange.id)
        .where(Exchange.code == "NSE", Stock.instrument_type == "EQUITY", Stock.is_active == True)  # noqa: E712
        .order_by(Stock.symbol.asc())
    ).scalars().all()

    frames: Dict[str, tuple[str, str, str, pd.DataFrame]] = {}
    for stk in eq_rows:
        rows = db.execute(
            select(HistoricalCandle)
            .where(
                HistoricalCandle.stock_id == stk.id,
                HistoricalCandle.timeframe == "1d",
                HistoricalCandle.data_source == "yahoo_finance_delayed",
            )
            .order_by(asc(HistoricalCandle.timestamp))
        ).scalars().all()
        if len(rows) < min_bars:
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
        if len(df) < min_bars:
            continue
        ind_df = prepare_symbol_research_frame(df, nifty_close_map, horizon_ml_split_ratio=0.60)
        cap_tier = resolve_cap_tier(stk.index_membership)
        frames[stk.symbol] = (stk.sector, cap_tier, stk.index_membership or "", ind_df)

    return frames, nifty_df


def persist_run(
    db,
    experiment_group: str,
    summary: dict,
    trades: list[dict],
    universe_tier: str = "ALL_NSE",
    segment: str = "DELIVERY",
):
    run = StrategyResearchRun(
        experiment_group=experiment_group,
        strategy_name=summary["strategy_name"],
        category=summary["category"],
        universe_tier=universe_tier,
        segment=segment,
        horizon_days=int(summary["horizon_days"]),
        exit_mode=str(summary["exit_mode"]),
        period_start=str(summary["period_start"]),
        period_end=str(summary["period_end"]),
        selection_status=str(summary["selection_status"]),
        sample_size=int(summary["sample_size"]),
        total_signals=int(summary["total_signals"]),
        directional_accuracy_pct=float(summary["directional_accuracy_pct"]),
        precision_pct=float(summary["precision_pct"]),
        recall_pct=float(summary["recall_pct"]),
        gross_return_pct=float(summary["gross_return_pct"]),
        net_return_pct=float(summary["net_return_pct"]),
        cagr_pct=float(summary["cagr_pct"]),
        max_drawdown_pct=float(summary["max_drawdown_pct"]),
        sharpe_ratio=float(summary["sharpe_ratio"]),
        sortino_ratio=float(summary["sortino_ratio"]),
        profit_factor=float(summary["profit_factor"]),
        win_rate_pct=float(summary["win_rate_pct"]),
        avg_win_pct=float(summary["avg_win_pct"]),
        avg_loss_pct=float(summary["avg_loss_pct"]),
        expectancy_per_trade_pct=float(summary["expectancy_per_trade_pct"]),
        turnover_pct=float(summary["turnover_pct"]),
        total_costs_inr=float(summary["total_costs_inr"]),
        total_slippage_inr=float(summary["total_slippage_inr"]),
        exposure_pct=float(summary["exposure_pct"]),
        bootstrap_ci_low_pct=float(summary["bootstrap_ci_low_pct"]),
        bootstrap_ci_high_pct=float(summary["bootstrap_ci_high_pct"]),
        bootstrap_p_value=float(summary["bootstrap_p_value"]),
        benchmark_name=str(summary.get("benchmark_name", "NIFTY50_PASSIVE")),
        benchmark_return_pct=float(summary.get("benchmark_return_pct", 0.0)),
        excess_return_pct=float(summary.get("excess_return_pct", 0.0)),
        frozen_params=summary.get("frozen_params", {}),
        regime_breakdown=summary.get("regime_breakdown", {}),
        sector_breakdown=summary.get("sector_breakdown", {}),
        fold_stability=summary.get("fold_stability", []),
        sensitivity_grid=summary.get("sensitivity_grid", []),
        equity_curve=summary.get("equity_curve", []),
        notes=summary.get("selection_reason"),
    )
    db.add(run)
    db.flush()
    for t in trades:
        db.add(
            ResearchTradeAttribution(
                run_id=run.id,
                symbol=t["symbol"],
                sector=t["sector"],
                cap_tier=t["cap_tier"],
                regime=t["regime"],
                side=t["side"],
                entry_date=t["entry_date"],
                exit_date=t["exit_date"],
                holding_days=int(t["holding_days"]),
                entry_price=float(t["entry_price"]),
                exit_price=float(t["exit_price"]),
                quantity=int(t["quantity"]),
                exit_reason=t["exit_reason"],
                gross_pnl_inr=float(t["gross_pnl_inr"]),
                brokerage_inr=float(t["brokerage_inr"]),
                statutory_charges_inr=float(t["statutory_charges_inr"]),
                slippage_inr=float(t["slippage_inr"]),
                net_pnl_inr=float(t["net_pnl_inr"]),
                net_return_pct=float(t["net_return_pct"]),
                mfe_pct=float(t.get("mfe_pct", 0.0)),
                mae_pct=float(t.get("mae_pct", 0.0)),
            )
        )
    db.commit()
    return str(run.id)


def main():
    db = SessionLocal()
    try:
        # Clear prior Phase 11 research runs so table always stays clean & repeatable
        db.execute(delete(ResearchTradeAttribution))
        db.execute(delete(StrategyResearchRun))
        db.commit()

        print("1. Auditing Phase 10 results...")
        p10_audit = run_phase10_attribution_audit(db)
        Path("/tmp/phase11_p10_audit.json").write_text(json.dumps(p10_audit, indent=2))
        print("   Phase 10 Audit:", p10_audit["reconciliation"], p10_audit["attribution"])

        print("2. Loading expanded 10-year genuine NSE universe...")
        universe_frames, nifty_df = load_real_universe(db, min_bars=1200)
        all_dates = sorted({d for _, _, _, df in universe_frames.values() for d in df["timestamp"].tolist()})
        oos_split_idx = int(len(all_dates) * 0.60)
        oos_start = all_dates[oos_split_idx]
        oos_end = all_dates[-1]

        # Passive & equal-weight benchmarks on exact untouched OOS period [60% .. 100%]
        n_oos = nifty_df[(nifty_df["timestamp"] >= oos_start) & (nifty_df["timestamp"] <= oos_end)]
        nifty_ret_pct = ((float(n_oos["close"].iloc[-1]) - float(n_oos["close"].iloc[0])) / float(n_oos["close"].iloc[0])) * 100.0 if len(n_oos) >= 2 else 0.0
        ew_rets = []
        for _, (_, _, _, df) in universe_frames.items():
            sub = df[(df["timestamp"] >= oos_start) & (df["timestamp"] <= oos_end)]
            if len(sub) >= 2:
                ew_rets.append(((float(sub["close"].iloc[-1]) - float(sub["close"].iloc[0])) / float(sub["close"].iloc[0])) * 100.0)
        ew_ret_pct = round(float(np.mean(ew_rets)), 2) if ew_rets else 0.0

        print(f"   Loaded {len(universe_frames)} equities | OOS Window: {oos_start.date()} -> {oos_end.date()} ({len(all_dates) - oos_split_idx} days)")
        print(f"   Benchmarks -> NIFTY50_PASSIVE: {nifty_ret_pct:.2f}% | EW_UNIVERSE: {ew_ret_pct:.2f}%")

        cost_cfg = IndianSegmentCostConfig.delivery_standard()

        print("3. Running Nested Walk-Forward Optimization across all 8 Research Strategies...")
        strategy_results = []
        for strat in STRATEGY_SPECS:
            summary, trades = nested_walk_forward_optimize(
                strategy_name=strat,
                universe_frames=universe_frames,
                all_sorted_dates=all_dates,
                segment_cfg=cost_cfg,
                benchmark_return_pct=nifty_ret_pct,
            )
            run_id = persist_run(db, "CORE_8_STRATEGIES_OOS", summary, trades, universe_tier="EXPANDED_NSE_41")
            summary["run_id"] = run_id
            strategy_results.append(summary)
            print(
                f"   [{summary['selection_status']:18s}] {strat:28s} | n={summary['sample_size']:3d} | hold={summary['horizon_days']:2d}d | {summary['exit_mode']:18s} | net={summary['net_return_pct']:+6.2f}% | CAGR={summary['cagr_pct']:+5.2f}% | Sharpe={summary['sharpe_ratio']:5.2f} | MaxDD={summary['max_drawdown_pct']:5.2f}% | CI=[{summary['bootstrap_ci_low_pct']:+.2f}%, {summary['bootstrap_ci_high_pct']:+.2f}%] p={summary['bootstrap_p_value']}"
            )

        print("4. Running Holding Period Sweep [1, 2, 3, 5, 10, 15, 20]d...")
        holding_sweep = []
        for strat in ("momentum_continuation", "trend_following", "longer_horizon_swing"):
            for hd in (1, 2, 3, 5, 10, 15, 20):
                res, trds = simulate_research_strategy(
                    strategy_name=strat,
                    universe_frames=universe_frames,
                    start_date=oos_start,
                    end_date=oos_end,
                    holding_days=hd,
                    exit_mode="ATR_TRAILING",
                    atr_stop_mult=2.5,
                    segment_cfg=cost_cfg,
                    benchmark_return_pct=nifty_ret_pct,
                )
                run_id = persist_run(db, "HOLDING_PERIOD_SWEEP", res, trds, universe_tier="EXPANDED_NSE_41")
                holding_sweep.append(
                    {
                        "run_id": run_id,
                        "strategy": strat,
                        "holding_days": hd,
                        "trades": res["sample_size"],
                        "gross_pct": res["gross_return_pct"],
                        "net_pct": res["net_return_pct"],
                        "sharpe": res["sharpe_ratio"],
                        "turnover_pct": res["turnover_pct"],
                        "costs_inr": res["total_costs_inr"],
                        "slippage_inr": res["total_slippage_inr"],
                    }
                )

        print("5. Running Universe Cap-Tier Comparison (NIFTY 50 vs NEXT 50 vs MIDCAP vs SMALLCAP LIQUID)...")
        cap_tier_results = []
        for tier in ("NIFTY 50", "NIFTY NEXT 50", "NIFTY MIDCAP", "SMALLCAP LIQUID"):
            sub_frames = {s: v for s, v in universe_frames.items() if v[1] == tier}
            if not sub_frames:
                continue
            for strat in ("momentum_continuation", "trend_following"):
                res, trds = simulate_research_strategy(
                    strategy_name=strat,
                    universe_frames=sub_frames,
                    start_date=oos_start,
                    end_date=oos_end,
                    holding_days=15,
                    exit_mode="ATR_TRAILING",
                    atr_stop_mult=2.5,
                    segment_cfg=cost_cfg,
                    benchmark_return_pct=nifty_ret_pct,
                )
                run_id = persist_run(db, "CAP_TIER_COHORTS", res, trds, universe_tier=tier)
                cap_tier_results.append(
                    {
                        "run_id": run_id,
                        "cap_tier": tier,
                        "stocks_count": len(sub_frames),
                        "strategy": strat,
                        "trades": res["sample_size"],
                        "net_pct": res["net_return_pct"],
                        "sharpe": res["sharpe_ratio"],
                        "max_dd_pct": res["max_drawdown_pct"],
                        "expectancy_pct": res["expectancy_per_trade_pct"],
                        "p_value": res["bootstrap_p_value"],
                    }
                )

        cost_matrix = compute_cost_attribution_matrix()
        bundle = {
            "oos_window": f"{oos_start.date().isoformat()} -> {oos_end.date().isoformat()}",
            "oos_days": len(all_dates) - oos_split_idx,
            "universe_equities_loaded": len(universe_frames),
            "nifty50_passive_return_pct": round(nifty_ret_pct, 2),
            "equal_weight_universe_return_pct": ew_ret_pct,
            "phase10_audit": {
                "reconciliation": p10_audit["reconciliation"],
                "attribution": p10_audit["attribution"],
            },
            "core_8_strategies": [
                {k: v for k, v in s.items() if k != "equity_curve"} for s in strategy_results
            ],
            "holding_period_sweep": holding_sweep,
            "cap_tier_results": cap_tier_results,
            "cost_matrix_summary": cost_matrix["matrix"],
        }
        Path("/tmp/phase11_research_results.json").write_text(json.dumps(bundle, indent=2))
        print("Completed Phase 11 Research & saved /tmp/phase11_research_results.json")
    finally:
        db.close()


if __name__ == "__main__":
    main()
