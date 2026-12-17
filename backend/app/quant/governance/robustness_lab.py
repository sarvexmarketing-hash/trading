"""Phase 13 Module 4: Automated Strategy Robustness Laboratory (A: Concentration, B: Stress, C: Param Stability, D: Regimes)."""

from __future__ import annotations

from typing import Any, Dict, List
import numpy as np
import pandas as pd

from app.quant.research.causal_engine import CausalExecutionConfig, run_causal_simulation
from app.quant.research.costs import IndianSegmentCostConfig


def run_strategy_robustness_suite(
    strategy_name: str,
    frozen_params: Dict[str, Any],
    universe_frames: Dict[str, tuple[str, str, str, pd.DataFrame]],
    oos_start,
    oos_end,
    nifty_return_pct: float = 0.0,
) -> Dict[str, Any]:
    """Run all four robustness axes and expose every scenario including failure boundaries."""
    hd = int(frozen_params.get("holding_days", 15))
    stp = float(frozen_params.get("atr_stop_mult", 2.8))
    ex_mode = str(frozen_params.get("exit_mode", "ATR_TRAILING"))
    cost_cfg = IndianSegmentCostConfig.delivery_standard()
    base_cfg = CausalExecutionConfig()

    base_sum, base_trades = run_causal_simulation(
        strategy_name=strategy_name,
        universe_frames=universe_frames,
        start_date=oos_start,
        end_date=oos_end,
        holding_days=hd,
        exit_mode=ex_mode,
        atr_stop_mult=stp,
        segment_cfg=cost_cfg,
        exec_cfg=base_cfg,
        benchmark_return_pct=nifty_return_pct,
    )

    # Identify top contributors dynamically for exact exclusions
    pnl_by_sym: Dict[str, float] = {}
    pnl_by_sec: Dict[str, float] = {}
    pnl_by_year: Dict[str, float] = {}
    for t in base_trades:
        s = str(t["symbol"])
        sec = str(t["sector"])
        yr = str(t["exit_date"])[:4]
        npnl = float(t["net_pnl_inr"])
        pnl_by_sym[s] = pnl_by_sym.get(s, 0.0) + npnl
        pnl_by_sec[sec] = pnl_by_sec.get(sec, 0.0) + npnl
        pnl_by_year[yr] = pnl_by_year.get(yr, 0.0) + npnl

    ranked_syms = [k for k, _ in sorted(pnl_by_sym.items(), key=lambda x: x[1], reverse=True)]
    top1 = ranked_syms[:1]
    top3 = ranked_syms[:3]
    top_sectors = [k for k, _ in sorted(pnl_by_sec.items(), key=lambda x: x[1], reverse=True)[:3]]
    best_year = max(pnl_by_year.items(), key=lambda x: x[1])[0] if pnl_by_year else None

    def _run_case(label: str, sub_frames: Dict, cfg: CausalExecutionConfig, h: int = hd, s: float = stp, em: str = ex_mode) -> Dict[str, Any]:
        if not sub_frames:
            return {"scenario": label, "available": False, "trades": 0, "net_return_pct": 0.0, "sharpe_ratio": 0.0, "max_drawdown_pct": 0.0}
        res, _ = run_causal_simulation(
            strategy_name=strategy_name,
            universe_frames=sub_frames,
            start_date=oos_start,
            end_date=oos_end,
            holding_days=h,
            exit_mode=em,
            atr_stop_mult=s,
            segment_cfg=cost_cfg,
            exec_cfg=cfg,
            benchmark_return_pct=nifty_return_pct,
        )
        return {
            "scenario": label,
            "available": True,
            "symbols_count": len(sub_frames),
            "trades": res["sample_size"],
            "net_return_pct": res["net_return_pct"],
            "cagr_pct": res["cagr_pct"],
            "sharpe_ratio": res["sharpe_ratio"],
            "max_drawdown_pct": res["max_drawdown_pct"],
            "p_value": res["bootstrap_p_value"],
            "total_costs_inr": res["total_costs_inr"],
            "total_slippage_inr": res["total_slippage_inr"],
            "partial_fills": res["diagnostics"].get("partial_fills", 0),
            "gap_down_sl_events": res["diagnostics"].get("gap_down_sl_events", 0),
        }

    # A. Concentration Matrix
    conc_matrix: List[Dict[str, Any]] = [
        _run_case("baseline_full_universe", universe_frames, base_cfg),
        _run_case(f"excl_top1_{'_'.join(top1) or 'none'}", {k: v for k, v in universe_frames.items() if k not in top1}, base_cfg),
        _run_case(f"excl_top3_{'_'.join(top3) or 'none'}", {k: v for k, v in universe_frames.items() if k not in top3}, base_cfg),
        _run_case("cap_large_nifty50_only", {k: v for k, v in universe_frames.items() if v[1] == "NIFTY 50"}, base_cfg),
        _run_case("cap_excl_nifty50", {k: v for k, v in universe_frames.items() if v[1] != "NIFTY 50"}, base_cfg),
    ]
    for sec in top_sectors:
        conc_matrix.append(
            _run_case(f"excl_sector_{sec.lower().replace(' ', '_')}", {k: v for k, v in universe_frames.items() if v[0] != sec}, base_cfg)
        )

    # Equal-weight security counterfactual (average PnL per traded symbol capped equally across traded names)
    if pnl_by_sym:
        mean_sym_pnl = float(np.mean(list(pnl_by_sym.values())))
        median_sym_pnl = float(np.median(list(pnl_by_sym.values())))
        eq_sec_ret_pct = round((mean_sym_pnl * len(pnl_by_sym) / 1_000_000.0) * 100.0, 2)
        med_sec_ret_pct = round((median_sym_pnl * len(pnl_by_sym) / 1_000_000.0) * 100.0, 2)
    else:
        eq_sec_ret_pct, med_sec_ret_pct = 0.0, 0.0

    # Fold & Best-Year exclusion analytics directly on realized ledger
    folds = base_sum.get("fold_stability", [])
    best_fold = max(folds, key=lambda f: float(f.get("net_pnl_inr", 0.0))) if folds else None
    excl_best_year_trades = [t for t in base_trades if str(t["exit_date"])[:4] != str(best_year)]
    excl_best_year_pnl = sum(float(t["net_pnl_inr"]) for t in excl_best_year_trades)
    excl_best_fold_trades = (
        [t for t in base_trades if not (best_fold["period"].split("..")[0] <= t["exit_date"] <= best_fold["period"].split("..")[1])]
        if best_fold
        else base_trades
    )
    excl_best_fold_pnl = sum(float(t["net_pnl_inr"]) for t in excl_best_fold_trades)

    # B. Execution Stress Matrix (including +1 bar delayed execution & strict partial fills)
    stress_specs = [
        ("slip_1_0x_baseline", CausalExecutionConfig(slippage_multiplier=1.0)),
        ("slip_1_5x", CausalExecutionConfig(slippage_multiplier=1.5)),
        ("slip_2_0x", CausalExecutionConfig(slippage_multiplier=2.0)),
        ("slip_3_0x", CausalExecutionConfig(slippage_multiplier=3.0)),
        ("wider_spread_2_5x", CausalExecutionConfig(slippage_multiplier=1.5, spread_multiplier=2.5)),
        ("reduced_liq_part_1_5pct", CausalExecutionConfig(max_participation_rate=0.015)),
        ("tight_partial_fill_0_5pct", CausalExecutionConfig(max_participation_rate=0.005)),
        ("combined_low_liq_stress", CausalExecutionConfig(slippage_multiplier=2.0, spread_multiplier=2.5, max_participation_rate=0.015)),
        ("delayed_execution_plus_1_bar", CausalExecutionConfig(delay_entry_bars=1)),
        ("no_gap_stop_control", CausalExecutionConfig(enforce_conservative_gap_stops=False)),
    ]
    stress_matrix = [_run_case(lbl, universe_frames, cfg) for lbl, cfg in stress_specs]

    # C. Parameter Sensitivity Matrix (small perturbations, wide perturbations, neighbors)
    param_combos = [
        ("small_hold_minus_2", max(5, hd - 2), stp, ex_mode),
        ("small_hold_plus_2", hd + 2, stp, ex_mode),
        ("small_stop_minus_0_3", hd, round(max(1.2, stp - 0.3), 2), ex_mode),
        ("small_stop_plus_0_3", hd, round(stp + 0.3, 2), ex_mode),
        ("wide_hold_10_stop_2_2", 10, 2.2, ex_mode),
        ("wide_hold_25_stop_3_6", 25, 3.6, ex_mode),
        ("neighbor_exit_ATR_TRAILING", hd, stp, "ATR_TRAILING"),
        ("neighbor_exit_PARTIAL_BOOKING", hd, stp, "PARTIAL_BOOKING"),
    ]
    param_matrix = [_run_case(lbl, universe_frames, base_cfg, h=h, s=s, em=em) for lbl, h, s, em in param_combos]
    param_sharpes = [float(p["sharpe_ratio"]) for p in param_matrix if p["available"]]

    # D. Regime Breakdown (Bull, Bear, Sideways, High Vol, Low Vol, Sector Rotation)
    reg_buckets: Dict[str, List[float]] = {
        "BULL_MARKET": [],
        "BEAR_MARKET": [],
        "SIDEWAYS_MARKET": [],
        "HIGH_VOLATILITY": [],
        "LOW_VOLATILITY": [],
        "NORMAL_VOLATILITY": [],
    }
    for t in base_trades:
        reg = str(t["regime"])
        r = float(t["net_return_pct"])
        if "STRONG_BULLISH" in reg:
            reg_buckets["BULL_MARKET"].append(r)
        elif "STRONG_BEARISH" in reg:
            reg_buckets["BEAR_MARKET"].append(r)
        else:
            reg_buckets["SIDEWAYS_MARKET"].append(r)
        if "HIGH_VOLATILITY" in reg:
            reg_buckets["HIGH_VOLATILITY"].append(r)
        elif "LOW_VOLATILITY" in reg:
            reg_buckets["LOW_VOLATILITY"].append(r)
        else:
            reg_buckets["NORMAL_VOLATILITY"].append(r)

    regime_matrix = {
        k: {
            "trades": len(vals),
            "win_rate_pct": round(sum(1 for x in vals if x > 0) / len(vals) * 100.0, 2) if vals else None,
            "avg_return_pct": round(float(np.mean(vals)), 3) if vals else None,
            "total_return_sum_pct": round(float(np.sum(vals)), 2) if vals else 0.0,
        }
        for k, vals in reg_buckets.items()
    }

    # Explicit Failure Conditions Summary
    failures = []
    ex_top3 = next((c for c in conc_matrix if c["scenario"].startswith("excl_top3_")), None)
    if ex_top3 and (ex_top3["net_return_pct"] < nifty_return_pct or ex_top3["p_value"] > 0.05):
        failures.append(f"CONCENTRATION_BREAK: Removing top-3 contributors ({', '.join(top3)}) drops return to {ex_top3['net_return_pct']}% (p={ex_top3['p_value']}).")
    del_exec = next((s for s in stress_matrix if s["scenario"] == "delayed_execution_plus_1_bar"), None)
    if del_exec:
        failures.append(f"DELAY_SENSITIVITY: +1 bar execution delay yields {del_exec['net_return_pct']}% (Sharpe {del_exec['sharpe_ratio']}).")
    if best_year:
        failures.append(f"BEST_YEAR_DEPENDENCY: Excluding {best_year} leaves {len(excl_best_year_trades)} trades totaling ₹{excl_best_year_pnl:,.2f}.")
    pos_folds = sum(1 for f in folds if float(f.get("net_pnl_inr", 0.0)) > 0)
    if len(folds) >= 3 and pos_folds < len(folds) - 1:
        failures.append(f"FOLD_INSTABILITY: Only {pos_folds}/{len(folds)} chronological OOS folds profitable.")

    return {
        "strategy_name": strategy_name,
        "frozen_params": frozen_params,
        "A_concentration": {
            "scenarios": conc_matrix,
            "top_1_symbol": top1[0] if top1 else None,
            "top_3_symbols": top3,
            "equal_weight_mean_counterfactual_pct": eq_sec_ret_pct,
            "median_symbol_counterfactual_pct": med_sec_ret_pct,
            "excl_best_fold": {
                "best_fold": best_fold["fold"] if best_fold else None,
                "remaining_trades": len(excl_best_fold_trades),
                "remaining_net_pnl_inr": round(excl_best_fold_pnl, 2),
            },
            "excl_best_year": {
                "best_year": best_year,
                "remaining_trades": len(excl_best_year_trades),
                "remaining_net_pnl_inr": round(excl_best_year_pnl, 2),
            },
        },
        "B_execution_stress": stress_matrix,
        "C_parameter_sensitivity": {
            "scenarios": param_matrix,
            "sharpe_range": [round(min(param_sharpes), 2), round(max(param_sharpes), 2)] if param_sharpes else [0.0, 0.0],
            "sharpe_std": round(float(np.std(param_sharpes)), 3) if len(param_sharpes) > 1 else 0.0,
            "fold_stability": folds,
        },
        "D_market_regimes": regime_matrix,
        "breaking_conditions": failures,
    }
