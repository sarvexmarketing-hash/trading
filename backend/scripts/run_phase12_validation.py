"""Phase 12 Comprehensive Validation Runner:
- Strict Causal Purged & Embargoed Nested Walk-Forward (PHASE12_CAUSAL_CORE)
- Momentum Concentration, Cap-Tier, Sector & Fold Ablations (PHASE12_MOMENTUM_ABLATIONS)
- Execution & Liquidity Stress Tests (PHASE12_STRESS_TESTS)
- Identical-Date Benchmark & Drift Suite
Never alters or deletes Phase 11 rows!
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import sys
from typing import Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app  # noqa: E402, F401 - macOS arm64 OpenMP safe import order
import numpy as np
import pandas as pd
from sqlalchemy import asc, delete, select

from app.db.models import Exchange, HistoricalCandle, ResearchTradeAttribution, Stock, StrategyResearchRun
from app.db.session import SessionLocal
from app.quant.research.causal_engine import (
    CausalExecutionConfig,
    prepare_causal_symbol_frame,
    run_causal_simulation,
    run_purged_nested_wf,
)
from app.quant.research.costs import IndianSegmentCostConfig, resolve_cap_tier
from app.quant.research.validation import compute_comprehensive_metrics


def load_phase12_universe(db, min_bars: int = 1200):
    """Load real Yahoo NSE historical equities + benchmark indices from PostgreSQL."""
    idx_rows = db.execute(
        select(Stock)
        .join(Exchange, Stock.exchange_id == Exchange.id)
        .where(Exchange.code == "NSE", Stock.instrument_type == "INDEX")
    ).scalars().all()
    index_frames: Dict[str, pd.DataFrame] = {}
    for stk in idx_rows:
        nrows = db.execute(
            select(HistoricalCandle)
            .where(HistoricalCandle.stock_id == stk.id, HistoricalCandle.timeframe == "1d", HistoricalCandle.data_source == "yahoo_finance_delayed")
            .order_by(asc(HistoricalCandle.timestamp))
        ).scalars().all()
        if nrows:
            idf = pd.DataFrame([{"timestamp": r.timestamp, "close": float(r.close)} for r in nrows]).drop_duplicates("timestamp").reset_index(drop=True)
            index_frames[stk.symbol] = idf

    nifty_df = index_frames.get("NIFTY50", pd.DataFrame())
    nifty_close_map = dict(zip(nifty_df["timestamp"], nifty_df["close"])) if not nifty_df.empty else {}

    eq_rows = db.execute(
        select(Stock)
        .join(Exchange, Stock.exchange_id == Exchange.id)
        .where(Exchange.code == "NSE", Stock.instrument_type == "EQUITY", Stock.is_active == True)  # noqa: E712
        .order_by(Stock.symbol.asc())
    ).scalars().all()

    raw_frames: Dict[str, tuple[str, str, str, pd.DataFrame]] = {}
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
        cap_tier = resolve_cap_tier(stk.index_membership)
        raw_frames[stk.symbol] = (stk.sector, cap_tier, stk.index_membership or "", df)

    all_dates = sorted({d for _, _, _, df in raw_frames.values() for d in df["timestamp"].tolist()})
    oos_split_idx = int(len(all_dates) * 0.60)
    dev_cutoff = all_dates[oos_split_idx - 1]
    oos_start = all_dates[oos_split_idx]
    oos_end = all_dates[-1]

    causal_frames: Dict[str, tuple[str, str, str, pd.DataFrame]] = {}
    for sym, (sec, cap, idx_mem, df) in raw_frames.items():
        c_df = prepare_causal_symbol_frame(df, nifty_close_map, dev_cutoff_date=dev_cutoff, purge_bars=20)
        causal_frames[sym] = (sec, cap, idx_mem, c_df)

    return causal_frames, index_frames, all_dates, oos_split_idx, dev_cutoff, oos_start, oos_end


def compute_benchmark_curve_stats(name: str, series_df: pd.DataFrame, start_dt, end_dt, initial_capital: float = 1_000_000.0) -> dict:
    sub = series_df[(series_df["timestamp"] >= start_dt) & (series_df["timestamp"] <= end_dt)].copy().reset_index(drop=True)
    if len(sub) < 2:
        return {"name": name, "available": False, "bars": len(sub)}
    p0 = float(sub["close"].iloc[0])
    eq_vals = (sub["close"] / p0) * initial_capital
    rets = sub["close"].pct_change().dropna()
    cum = eq_vals.cummax()
    dd = ((cum - eq_vals) / cum.replace(0.0, np.nan)).fillna(0.0)
    years = max(0.25, len(sub) / 252.0)
    total_ret = ((float(eq_vals.iloc[-1]) - initial_capital) / initial_capital) * 100.0
    cagr = (((float(eq_vals.iloc[-1]) / initial_capital) ** (1.0 / years)) - 1.0) * 100.0
    ann_vol = float(rets.std() * math.sqrt(252.0) * 100.0) if len(rets) > 1 else 0.0
    mean_d = float(rets.mean())
    std_d = float(rets.std())
    sharpe = (mean_d / std_d) * math.sqrt(252.0) if std_d > 1e-9 else 0.0
    down = rets[rets < 0]
    down_std = float(down.std()) if len(down) > 1 else 1e-9
    sortino = (mean_d / max(down_std, 1e-9)) * math.sqrt(252.0)
    return {
        "name": name,
        "available": True,
        "bars": len(sub),
        "start_date": pd.Timestamp(sub["timestamp"].iloc[0]).date().isoformat(),
        "end_date": pd.Timestamp(sub["timestamp"].iloc[-1]).date().isoformat(),
        "net_return_pct": round(total_ret, 2),
        "cagr_pct": round(cagr, 2),
        "max_drawdown_pct": round(float(dd.max() * 100.0), 2),
        "annualized_vol_pct": round(ann_vol, 2),
        "sharpe_ratio": round(sharpe, 2),
        "sortino_ratio": round(sortino, 2),
        "exposure_pct": 100.0,
    }


def persist_phase12_run(
    db,
    experiment_group: str,
    summary: dict,
    trades: list[dict],
    universe_tier: str = "ALL_NSE",
    segment: str = "DELIVERY",
    survivorship_status: str = "SURVIVORSHIP_BIASED_PARTIAL_PIT",
) -> str:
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
        execution_engine_version="phase12_causal_v1",
        survivorship_status=survivorship_status,
        purge_embargo_bars=int(summary.get("purge_embargo_bars", 20)),
        integrity_flags={
            "next_bar_open": bool(summary.get("execution_config", {}).get("enforce_next_bar_open", True)),
            "conservative_gap_stops": bool(summary.get("execution_config", {}).get("enforce_conservative_gap_stops", True)),
            "stop_before_target": bool(summary.get("execution_config", {}).get("enforce_stop_before_target", True)),
            "prior_bar_trailing": bool(summary.get("execution_config", {}).get("enforce_prior_bar_trailing", True)),
            "zero_vol_block": bool(summary.get("execution_config", {}).get("enforce_zero_vol_block", True)),
            "slippage_multiplier": summary.get("execution_config", {}).get("slippage_multiplier", 1.0),
            "spread_multiplier": summary.get("execution_config", {}).get("spread_multiplier", 1.0),
            "max_participation_rate": summary.get("execution_config", {}).get("max_participation_rate", 0.05),
            "diagnostics": summary.get("diagnostics", {}),
        },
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
        # Delete ONLY prior PHASE12_* runs, NEVER Phase 11 runs!
        p12_run_ids = select(StrategyResearchRun.id).where(StrategyResearchRun.experiment_group.like("PHASE12_%"))
        db.execute(delete(ResearchTradeAttribution).where(ResearchTradeAttribution.run_id.in_(p12_run_ids)))
        db.execute(delete(StrategyResearchRun).where(StrategyResearchRun.experiment_group.like("PHASE12_%")))
        db.commit()

        p11_count = len(db.execute(select(StrategyResearchRun.id).where(~StrategyResearchRun.experiment_group.like("PHASE12_%"))).scalars().all())
        print(f"Preserved Phase 11 runs: {p11_count}")

        print("1. Loading NSE universe & building strictly purged causal frames...")
        universe_frames, index_frames, all_dates, oos_split_idx, dev_cutoff, oos_start, oos_end = load_phase12_universe(db, min_bars=1200)
        print(f"   Loaded {len(universe_frames)} equities | Dev<= {dev_cutoff.date()} | OOS {oos_start.date()}..{oos_end.date()} ({len(all_dates)-oos_split_idx} bars)")

        # Benchmarks on identical OOS dates
        benchmarks = {}
        for idx_sym in ["NIFTY50", "NIFTYBANK", "NIFTY_NEXT50", "NIFTY_MIDCAP100"]:
            if idx_sym in index_frames:
                benchmarks[idx_sym] = compute_benchmark_curve_stats(idx_sym, index_frames[idx_sym], oos_start, oos_end)

        # Daily equal-weight active universe & historical drift baseline
        oos_dates = all_dates[oos_split_idx:]
        close_panel = pd.DataFrame({
            sym: df.set_index("timestamp")["close"] for sym, (_, _, _, df) in universe_frames.items()
        }).sort_index()
        oos_rets_panel = close_panel.pct_change().loc[oos_dates[0]:oos_dates[-1]]
        ew_daily = oos_rets_panel.mean(axis=1, skipna=True).fillna(0.0)
        ew_eq = (1.0 + ew_daily).cumprod() * 1_000_000.0
        ew_df = pd.DataFrame({"timestamp": ew_eq.index, "close": ew_eq.values})
        benchmarks["EW_UNIVERSE"] = compute_benchmark_curve_stats("EW_UNIVERSE", ew_df, ew_eq.index[0], ew_eq.index[-1])

        # Historical drift: pre-OOS CAGR applied as constant daily drift vs actual OOS EW residual
        dev_rets_panel = close_panel.pct_change().loc[:dev_cutoff]
        mean_dev_daily = float(dev_rets_panel.mean(axis=1, skipna=True).mean())
        drift_eq = pd.Series((1.0 + mean_dev_daily) ** np.arange(len(oos_dates)) * 1_000_000.0, index=oos_dates)
        benchmarks["HIST_DRIFT_DEV_EXTRAPOLATED"] = {
            "name": "HIST_DRIFT_DEV_EXTRAPOLATED",
            "available": True,
            "bars": len(oos_dates),
            "start_date": pd.Timestamp(oos_dates[0]).date().isoformat(),
            "end_date": pd.Timestamp(oos_dates[-1]).date().isoformat(),
            "net_return_pct": round(((float(drift_eq.iloc[-1]) - 1_000_000.0) / 1_000_000.0) * 100.0, 2),
            "mean_daily_dev_bps": round(mean_dev_daily * 10000.0, 2),
        }

        nifty_ret = float(benchmarks.get("NIFTY50", {}).get("net_return_pct", 0.0))
        cost_cfg = IndianSegmentCostConfig.delivery_standard()
        base_exec = CausalExecutionConfig()

        # 2. Core Phase 12 Causal Purged Nested WF
        core_strategies = [
            "longer_horizon_swing",
            "momentum_continuation",
            "trend_following",
            "multi_timeframe_confirmation",
            "sector_relative_strength",
            "vol_contraction_expansion",
            "breakout_confirmation",
            "mean_reversion",
        ]
        core_results = []
        mom_frozen = None
        swing_frozen = None

        print("2. Running PHASE12_CAUSAL_CORE purged nested walk-forward...")
        for s_name in core_strategies:
            summary, trades = run_purged_nested_wf(
                strategy_name=s_name,
                universe_frames=universe_frames,
                all_sorted_dates=all_dates,
                segment_cfg=cost_cfg,
                exec_cfg=base_exec,
                benchmark_return_pct=nifty_ret,
                purge_embargo_bars=25,
            )
            persist_phase12_run(db, "PHASE12_CAUSAL_CORE", summary, trades)
            core_results.append({k: v for k, v in summary.items() if k not in ("equity_curve", "sensitivity_grid")})
            if s_name == "momentum_continuation":
                mom_frozen = summary["frozen_params"]
                mom_full_trades = trades
                mom_full_summary = summary
            elif s_name == "longer_horizon_swing":
                swing_frozen = summary["frozen_params"]
            print(
                f"   [CAUSAL CORE] {s_name:<30} trades={summary['sample_size']:<4} "
                f"net={summary['net_return_pct']:>+7.2f}% sharpe={summary['sharpe_ratio']:>5.2f} "
                f"dd={summary['max_drawdown_pct']:>5.2f}% p={summary['bootstrap_p_value']:>5.3f} "
                f"status={summary['selection_status']} gaps={summary['diagnostics'].get('gap_down_sl_events', 0)}"
            )

        # 3. Momentum Concentration, Cap-Tier, Sector & Fold Ablations under strict causal rules
        print("3. Running PHASE12_MOMENTUM_ABLATIONS...")
        assert mom_frozen is not None
        ablation_rows = []

        # Identify best stock in causal momentum baseline
        by_sym: Dict[str, float] = {}
        for t in mom_full_trades:
            by_sym[t["symbol"]] = by_sym.get(t["symbol"], 0.0) + float(t["net_pnl_inr"])
        best_sym = max(by_sym.items(), key=lambda x: x[1])[0] if by_sym else "BSE"

        cohort_defs: List[tuple[str, str, Dict[str, tuple[str, str, str, pd.DataFrame]]]] = [
            ("momentum_baseline_causal", "ALL_NSE", universe_frames),
            ("momentum_excl_BSE", "EXCL_BSE", {k: v for k, v in universe_frames.items() if k != "BSE"}),
            ("momentum_excl_SUZLON", "EXCL_SUZLON", {k: v for k, v in universe_frames.items() if k != "SUZLON"}),
            ("momentum_excl_MCX", "EXCL_MCX", {k: v for k, v in universe_frames.items() if k != "MCX"}),
            ("momentum_excl_BSE_SUZLON_MCX", "EXCL_TOP3", {k: v for k, v in universe_frames.items() if k not in ("BSE", "SUZLON", "MCX")}),
            (f"momentum_excl_best_{best_sym}", f"EXCL_{best_sym}", {k: v for k, v in universe_frames.items() if k != best_sym}),
            ("momentum_large_cap_nifty50", "NIFTY50_ONLY", {k: v for k, v in universe_frames.items() if v[1] == "NIFTY 50"}),
            ("momentum_next50_only", "NEXT50_ONLY", {k: v for k, v in universe_frames.items() if v[1] == "NIFTY NEXT 50"}),
            ("momentum_midcap_only", "MIDCAP_ONLY", {k: v for k, v in universe_frames.items() if v[1] == "NIFTY MIDCAP"}),
            ("momentum_smallcap_only", "SMALLCAP_ONLY", {k: v for k, v in universe_frames.items() if v[1] == "SMALLCAP LIQUID"}),
        ]

        # Also add sector cohorts with >= 3 symbols
        sectors = sorted({v[0] for v in universe_frames.values()})
        for sec in sectors:
            sub_f = {k: v for k, v in universe_frames.items() if v[0] == sec}
            if len(sub_f) >= 3:
                cohort_defs.append((f"momentum_sector_{sec.lower().replace(' ', '_')}", f"SECTOR_{sec.upper()}", sub_f))

        for label, tier, sub_frames in cohort_defs:
            if not sub_frames:
                continue
            s_sum, s_tr = run_causal_simulation(
                strategy_name="momentum_continuation",
                universe_frames=sub_frames,
                start_date=oos_start,
                end_date=oos_end,
                holding_days=int(mom_frozen["holding_days"]),
                exit_mode=str(mom_frozen["exit_mode"]),
                atr_stop_mult=float(mom_frozen["atr_stop_mult"]),
                segment_cfg=cost_cfg,
                exec_cfg=base_exec,
                benchmark_return_pct=nifty_ret,
            )
            s_sum_copy = {**s_sum, "strategy_name": label, "frozen_params": mom_frozen, "purge_embargo_bars": 25}
            persist_phase12_run(db, "PHASE12_MOMENTUM_ABLATIONS", s_sum_copy, s_tr, universe_tier=tier)
            ablation_rows.append(
                {
                    "ablation": label,
                    "universe_tier": tier,
                    "symbols_count": len(sub_frames),
                    "sample_size": s_sum["sample_size"],
                    "net_return_pct": s_sum["net_return_pct"],
                    "cagr_pct": s_sum["cagr_pct"],
                    "max_drawdown_pct": s_sum["max_drawdown_pct"],
                    "sharpe_ratio": s_sum["sharpe_ratio"],
                    "sortino_ratio": s_sum["sortino_ratio"],
                    "profit_factor": s_sum["profit_factor"],
                    "expectancy_per_trade_pct": s_sum["expectancy_per_trade_pct"],
                    "bootstrap_ci_low_pct": s_sum["bootstrap_ci_low_pct"],
                    "bootstrap_ci_high_pct": s_sum["bootstrap_ci_high_pct"],
                    "bootstrap_p_value": s_sum["bootstrap_p_value"],
                    "selection_status": s_sum["selection_status"],
                }
            )
            print(
                f"   [ABLATION] {label:<32} syms={len(sub_frames):<2} tr={s_sum['sample_size']:<3} "
                f"net={s_sum['net_return_pct']:>+7.2f}% sharpe={s_sum['sharpe_ratio']:>5.2f} "
                f"dd={s_sum['max_drawdown_pct']:>5.2f}% p={s_sum['bootstrap_p_value']:>5.3f}"
            )

        # Chronological per-fold OOS breakdown (F1..F4) + Excl Best Fold
        n_oos = len(oos_dates)
        fold_size = max(1, n_oos // 4)
        fold_results = []
        for f_idx in range(4):
            f_start = oos_dates[f_idx * fold_size]
            f_end = oos_dates[-1] if f_idx == 3 else oos_dates[(f_idx + 1) * fold_size - 1]
            n_f = compute_benchmark_curve_stats(f"NIFTY_F{f_idx+1}", index_frames["NIFTY50"], f_start, f_end) if "NIFTY50" in index_frames else {"net_return_pct": 0.0}
            f_sum, f_tr = run_causal_simulation(
                strategy_name="momentum_continuation",
                universe_frames=universe_frames,
                start_date=f_start,
                end_date=f_end,
                holding_days=int(mom_frozen["holding_days"]),
                exit_mode=str(mom_frozen["exit_mode"]),
                atr_stop_mult=float(mom_frozen["atr_stop_mult"]),
                segment_cfg=cost_cfg,
                exec_cfg=base_exec,
                benchmark_return_pct=float(n_f.get("net_return_pct", 0.0)),
            )
            fold_results.append(
                {
                    "fold": f"F{f_idx+1}",
                    "start": pd.Timestamp(f_start).date().isoformat(),
                    "end": pd.Timestamp(f_end).date().isoformat(),
                    "nifty_ret_pct": float(n_f.get("net_return_pct", 0.0)),
                    "sample_size": f_sum["sample_size"],
                    "net_return_pct": f_sum["net_return_pct"],
                    "max_drawdown_pct": f_sum["max_drawdown_pct"],
                    "sharpe_ratio": f_sum["sharpe_ratio"],
                    "win_rate_pct": f_sum["win_rate_pct"],
                    "bootstrap_p_value": f_sum["bootstrap_p_value"],
                }
            )
            print(f"   [FOLD F{f_idx+1}] {fold_results[-1]['start']}..{fold_results[-1]['end']} | net={f_sum['net_return_pct']:>+7.2f}% nifty={n_f.get('net_return_pct', 0.0):>+6.2f}% sharpe={f_sum['sharpe_ratio']:>5.2f} dd={f_sum['max_drawdown_pct']:>5.2f}%")

        best_fold = max(fold_results, key=lambda x: x["net_return_pct"])["fold"]
        # Recompute Excl Best Fold directly from mom_full_trades / equity excluding best fold dates
        bf_row = [r for r in fold_results if r["fold"] == best_fold][0]
        excl_bf_trades = [t for t in mom_full_trades if not (bf_row["start"] <= t["exit_date"] <= bf_row["end"])]
        excl_bf_pnl = sum(t["net_pnl_inr"] for t in excl_bf_trades)
        excl_bf_rets = np.array([t["net_return_pct"] for t in excl_bf_trades], dtype=float)
        # Bootstrap p-value on excl_best_fold trades
        if len(excl_bf_rets) >= 2:
            rng = np.random.default_rng(42)
            boots = rng.choice(excl_bf_rets, size=(1000, len(excl_bf_rets)), replace=True).mean(axis=1)
            excl_bf_p = round(float(np.mean(boots <= 0.0)), 4)
            excl_bf_ci_lo = round(float(np.percentile(boots, 2.5)), 3)
            excl_bf_ci_hi = round(float(np.percentile(boots, 97.5)), 3)
        else:
            excl_bf_p, excl_bf_ci_lo, excl_bf_ci_hi = 1.0, 0.0, 0.0
        excl_best_fold_summary = {
            "excluded_fold": best_fold,
            "excluded_window": f"{bf_row['start']}..{bf_row['end']}",
            "remaining_trades": len(excl_bf_trades),
            "remaining_net_pnl_inr": round(excl_bf_pnl, 2),
            "mean_trade_return_pct": round(float(np.mean(excl_bf_rets)), 3) if len(excl_bf_rets) else 0.0,
            "bootstrap_ci_low_pct": excl_bf_ci_lo,
            "bootstrap_ci_high_pct": excl_bf_ci_hi,
            "bootstrap_p_value": excl_bf_p,
        }

        # 4. Execution & Liquidity Stress Tests on momentum_continuation & longer_horizon_swing
        print("4. Running PHASE12_STRESS_TESTS...")
        stress_configs = [
            ("BASE_1_0X", CausalExecutionConfig(slippage_multiplier=1.0, spread_multiplier=1.0, max_participation_rate=0.05)),
            ("SLIP_1_5X", CausalExecutionConfig(slippage_multiplier=1.5, spread_multiplier=1.0, max_participation_rate=0.05)),
            ("SLIP_2_0X", CausalExecutionConfig(slippage_multiplier=2.0, spread_multiplier=1.0, max_participation_rate=0.05)),
            ("SLIP_3_0X", CausalExecutionConfig(slippage_multiplier=3.0, spread_multiplier=1.0, max_participation_rate=0.05)),
            ("WIDE_SPREAD_2_5X", CausalExecutionConfig(slippage_multiplier=1.5, spread_multiplier=2.5, max_participation_rate=0.05)),
            ("LOW_PARTICIPATION_1_5PCT", CausalExecutionConfig(slippage_multiplier=1.0, spread_multiplier=1.0, max_participation_rate=0.015)),
            ("COMBINED_LOW_LIQ_STRESS", CausalExecutionConfig(slippage_multiplier=2.0, spread_multiplier=2.5, max_participation_rate=0.015)),
            ("NO_GAP_STOP_CONTROL_LEGACY_GAP", CausalExecutionConfig(slippage_multiplier=1.0, spread_multiplier=1.0, enforce_conservative_gap_stops=False)),
        ]
        stress_results = []
        for target_strat, f_params in [("momentum_continuation", mom_frozen), ("longer_horizon_swing", swing_frozen)]:
            assert f_params is not None
            for s_label, s_cfg in stress_configs:
                st_sum, st_tr = run_causal_simulation(
                    strategy_name=target_strat,
                    universe_frames=universe_frames,
                    start_date=oos_start,
                    end_date=oos_end,
                    holding_days=int(f_params["holding_days"]),
                    exit_mode=str(f_params["exit_mode"]),
                    atr_stop_mult=float(f_params["atr_stop_mult"]),
                    segment_cfg=cost_cfg,
                    exec_cfg=s_cfg,
                    benchmark_return_pct=nifty_ret,
                )
                run_obj = {**st_sum, "strategy_name": f"{target_strat}__{s_label}", "frozen_params": f_params, "purge_embargo_bars": 25}
                persist_phase12_run(db, "PHASE12_STRESS_TESTS", run_obj, st_tr, universe_tier=s_label)
                stress_results.append(
                    {
                        "base_strategy": target_strat,
                        "stress_case": s_label,
                        "sample_size": st_sum["sample_size"],
                        "gross_return_pct": st_sum["gross_return_pct"],
                        "net_return_pct": st_sum["net_return_pct"],
                        "sharpe_ratio": st_sum["sharpe_ratio"],
                        "max_drawdown_pct": st_sum["max_drawdown_pct"],
                        "total_costs_inr": st_sum["total_costs_inr"],
                        "total_slippage_inr": st_sum["total_slippage_inr"],
                        "partial_fills": st_sum["diagnostics"].get("partial_fills", 0),
                        "gap_down_sl_events": st_sum["diagnostics"].get("gap_down_sl_events", 0),
                        "gap_down_extra_loss_inr": st_sum["diagnostics"].get("gap_down_extra_loss_inr", 0.0),
                        "selection_status": st_sum["selection_status"],
                    }
                )
                print(
                    f"   [STRESS] {target_strat:<22} {s_label:<28} net={st_sum['net_return_pct']:>+7.2f}% "
                    f"sharpe={st_sum['sharpe_ratio']:>5.2f} slip_inr={st_sum['total_slippage_inr']:>9.0f}"
                )

        # Top symbol contributors in causal momentum
        top_contributors = sorted(
            [
                {
                    "symbol": sym,
                    "trades": sum(1 for t in mom_full_trades if t["symbol"] == sym),
                    "net_pnl_inr": round(pnl, 2),
                    "share_of_total_profit_pct": round((pnl / max(1.0, sum(t["net_pnl_inr"] for t in mom_full_trades))) * 100.0, 2),
                }
                for sym, pnl in by_sym.items()
            ],
            key=lambda x: x["net_pnl_inr"],
            reverse=True,
        )

        # Fetch Phase 11 legacy baseline rows for side-by-side comparison
        p11_core = (
            db.execute(
                select(StrategyResearchRun)
                .where(StrategyResearchRun.experiment_group == "CORE_8_STRATEGIES_OOS")
                .order_by(StrategyResearchRun.sharpe_ratio.desc())
            )
            .scalars()
            .all()
        )
        p11_vs_p12 = []
        p12_by_name = {r["strategy_name"]: r for r in core_results}
        for r11 in p11_core:
            r12 = p12_by_name.get(r11.strategy_name)
            p11_vs_p12.append(
                {
                    "strategy_name": r11.strategy_name,
                    "p11_legacy_net_pct": r11.net_return_pct,
                    "p11_legacy_sharpe": r11.sharpe_ratio,
                    "p11_legacy_max_dd_pct": r11.max_drawdown_pct,
                    "p11_legacy_status": r11.selection_status,
                    "p12_causal_net_pct": r12["net_return_pct"] if r12 else None,
                    "p12_causal_sharpe": r12["sharpe_ratio"] if r12 else None,
                    "p12_causal_max_dd_pct": r12["max_drawdown_pct"] if r12 else None,
                    "p12_causal_p_value": r12["bootstrap_p_value"] if r12 else None,
                    "p12_causal_status": r12["selection_status"] if r12 else None,
                    "delta_net_pct": round((r12["net_return_pct"] - r11.net_return_pct), 2) if r12 else None,
                }
            )

        payload = {
            "meta": {
                "universe_count": len(universe_frames),
                "total_dates": len(all_dates),
                "dev_cutoff": pd.Timestamp(dev_cutoff).date().isoformat(),
                "oos_start": pd.Timestamp(oos_start).date().isoformat(),
                "oos_end": pd.Timestamp(oos_end).date().isoformat(),
                "oos_bars": len(oos_dates),
                "preserved_phase11_runs": p11_count,
                "best_stock_in_causal_momentum": best_sym,
            },
            "benchmarks": benchmarks,
            "p11_vs_p12_comparison": p11_vs_p12,
            "causal_core_results": core_results,
            "momentum_ablations": ablation_rows,
            "momentum_folds": fold_results,
            "momentum_excl_best_fold": excl_best_fold_summary,
            "momentum_top_contributors": top_contributors[:15],
            "stress_tests": stress_results,
        }
        Path("/tmp/phase12_validation_results.json").write_text(json.dumps(payload, indent=2))
        print("\nSaved complete Phase 12 validation suite -> /tmp/phase12_validation_results.json")
    finally:
        db.close()


if __name__ == "__main__":
    main()
