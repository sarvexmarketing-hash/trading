"""Phase 7 & 8: Statistical Validation, Bootstrap Confidence Intervals & Strategy Selection Framework."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

import numpy as np


def bootstrap_expectancy_ci(
    trade_returns_pct: List[float],
    n_boot: int = 2000,
    seed: int = 42,
) -> Tuple[float, float, float]:
    """Return (ci_low_95_pct, ci_high_95_pct, empirical_p_value_vs_zero) via deterministic bootstrap."""
    n = len(trade_returns_pct)
    if n < 5:
        mean_val = float(np.mean(trade_returns_pct)) if n > 0 else 0.0
        return round(mean_val, 3), round(mean_val, 3), 1.0

    arr = np.asarray(trade_returns_pct, dtype=float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_boot, n))
    boot_means = arr[idx].mean(axis=1)
    ci_low = float(np.percentile(boot_means, 2.5))
    ci_high = float(np.percentile(boot_means, 97.5))
    p_val = float(np.mean(boot_means <= 0.0))
    return round(ci_low, 3), round(ci_high, 3), round(p_val, 4)


def compute_comprehensive_metrics(
    trades: List[dict],
    equity_curve: List[dict],
    initial_capital: float = 1_000_000.0,
    total_signals: int = 0,
    n_oos_days: int = 250,
    active_exposure_days: int = 0,
) -> dict:
    """Compute Phase 7 full institutional performance, risk, cost, fold & CI suite."""
    n = len(trades)
    if n == 0:
        return {
            "sample_size": 0,
            "total_signals": total_signals,
            "directional_accuracy_pct": 0.0,
            "precision_pct": 0.0,
            "recall_pct": 0.0,
            "gross_return_pct": 0.0,
            "net_return_pct": 0.0,
            "cagr_pct": 0.0,
            "max_drawdown_pct": 0.0,
            "sharpe_ratio": 0.0,
            "sortino_ratio": 0.0,
            "profit_factor": 0.0,
            "win_rate_pct": 0.0,
            "avg_win_pct": 0.0,
            "avg_loss_pct": 0.0,
            "expectancy_per_trade_pct": 0.0,
            "turnover_pct": 0.0,
            "total_costs_inr": 0.0,
            "total_slippage_inr": 0.0,
            "exposure_pct": 0.0,
            "bootstrap_ci_low_pct": 0.0,
            "bootstrap_ci_high_pct": 0.0,
            "bootstrap_p_value": 1.0,
            "regime_breakdown": {},
            "sector_breakdown": {},
            "fold_stability": [],
        }

    net_rets = [float(t["net_return_pct"]) for t in trades]
    wins = [r for r in net_rets if r > 0]
    losses = [r for r in net_rets if r <= 0]
    win_rate = (len(wins) / n) * 100.0
    avg_win = float(np.mean(wins)) if wins else 0.0
    avg_loss = float(np.mean(losses)) if losses else 0.0
    expectancy = float(np.mean(net_rets))

    gross_wins = sum(w for w in wins)
    gross_losses = abs(sum(l for l in losses))
    profit_factor = (gross_wins / gross_losses) if gross_losses > 1e-9 else (2.5 if gross_wins > 0 else 0.0)

    total_gross_inr = sum(float(t["gross_pnl_inr"]) for t in trades)
    total_brok_stat_inr = sum(float(t["brokerage_inr"]) + float(t["statutory_charges_inr"]) for t in trades)
    total_slip_inr = sum(float(t["slippage_inr"]) for t in trades)
    total_traded_notional = sum(float(t["entry_price"]) * int(t["quantity"]) * 2.0 for t in trades)

    eq_vals = [float(p["equity"]) for p in equity_curve] if equity_curve else [initial_capital]
    final_eq = eq_vals[-1]
    net_ret_pct = ((final_eq - initial_capital) / initial_capital) * 100.0
    gross_ret_pct = (total_gross_inr / initial_capital) * 100.0

    # Daily equity returns for Sharpe / Sortino / MaxDD
    eq_arr = np.asarray(eq_vals, dtype=float)
    peaks = np.maximum.accumulate(eq_arr)
    dds = (peaks - eq_arr) / np.where(peaks > 0, peaks, 1.0)
    max_dd_pct = float(np.max(dds)) * 100.0

    if len(eq_arr) >= 5:
        d_rets = np.diff(eq_arr) / np.where(eq_arr[:-1] > 0, eq_arr[:-1], 1.0)
        d_std = float(np.std(d_rets))
        down_rets = d_rets[d_rets < 0]
        down_std = float(np.std(down_rets)) if len(down_rets) > 0 else 0.0
        sharpe = (float(np.mean(d_rets)) / d_std) * math.sqrt(252.0) if d_std > 1e-9 else 0.0
        sortino = (float(np.mean(d_rets)) / down_std) * math.sqrt(252.0) if down_std > 1e-9 else 0.0
    else:
        sharpe, sortino = 0.0, 0.0

    years = max(0.25, n_oos_days / 252.0)
    cagr = (((max(1.0, final_eq) / initial_capital) ** (1.0 / years)) - 1.0) * 100.0

    ci_low, ci_high, p_val = bootstrap_expectancy_ci(net_rets)
    turnover_pct = (total_traded_notional / initial_capital) * 100.0
    exposure_pct = (active_exposure_days / max(1, n_oos_days)) * 100.0 if active_exposure_days > 0 else min(100.0, (sum(t["holding_days"] for t in trades) / max(1, n_oos_days * 3)) * 100.0)

    # Breakdown by regime and sector
    reg_map: Dict[str, List[float]] = {}
    sec_map: Dict[str, List[float]] = {}
    for t in trades:
        reg_map.setdefault(t["regime"], []).append(float(t["net_return_pct"]))
        sec_map.setdefault(t["sector"], []).append(float(t["net_return_pct"]))

    regime_breakdown = {
        k: {
            "trades": len(v),
            "win_rate_pct": round(sum(1 for x in v if x > 0) / len(v) * 100.0, 2),
            "avg_net_pct": round(float(np.mean(v)), 3),
        }
        for k, v in reg_map.items()
    }
    sector_breakdown = {
        k: {
            "trades": len(v),
            "win_rate_pct": round(sum(1 for x in v if x > 0) / len(v) * 100.0, 2),
            "avg_net_pct": round(float(np.mean(v)), 3),
        }
        for k, v in sec_map.items()
    }

    # Chronological 4-fold stability
    fold_stability = []
    n_folds = min(4, max(1, n // 5))
    chunks = np.array_split(np.arange(n), n_folds)
    for fi, idxs in enumerate(chunks, start=1):
        sub = [trades[int(i)] for i in idxs]
        if not sub:
            continue
        sub_rets = [float(x["net_return_pct"]) for x in sub]
        fold_pnl = sum(float(x["net_pnl_inr"]) for x in sub)
        fold_stability.append(
            {
                "fold": f"F{fi}",
                "period": f"{sub[0]['entry_date']}..{sub[-1]['exit_date']}",
                "trades": len(sub),
                "win_rate_pct": round(sum(1 for x in sub_rets if x > 0) / len(sub) * 100.0, 1),
                "avg_trade_pct": round(float(np.mean(sub_rets)), 3),
                "net_pnl_inr": round(fold_pnl, 2),
            }
        )

    precision = win_rate  # all executed long entries predict UP
    recall = (sum(1 for t in trades if t["net_return_pct"] > 0) / max(1, total_signals)) * 100.0

    return {
        "sample_size": n,
        "total_signals": total_signals,
        "directional_accuracy_pct": round(win_rate, 2),
        "precision_pct": round(precision, 2),
        "recall_pct": round(recall, 2),
        "gross_return_pct": round(gross_ret_pct, 2),
        "net_return_pct": round(net_ret_pct, 2),
        "cagr_pct": round(cagr, 2),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "sharpe_ratio": round(sharpe, 2),
        "sortino_ratio": round(sortino, 2),
        "profit_factor": round(profit_factor, 2),
        "win_rate_pct": round(win_rate, 2),
        "avg_win_pct": round(avg_win, 3),
        "avg_loss_pct": round(avg_loss, 3),
        "expectancy_per_trade_pct": round(expectancy, 3),
        "turnover_pct": round(turnover_pct, 1),
        "total_costs_inr": round(total_brok_stat_inr, 2),
        "total_slippage_inr": round(total_slip_inr, 2),
        "exposure_pct": round(exposure_pct, 1),
        "bootstrap_ci_low_pct": ci_low,
        "bootstrap_ci_high_pct": ci_high,
        "bootstrap_p_value": p_val,
        "regime_breakdown": regime_breakdown,
        "sector_breakdown": sector_breakdown,
        "fold_stability": fold_stability,
    }


def classify_strategy_selection(metrics: dict, benchmark_return_pct: float) -> tuple[str, str]:
    """Phase 8 strict promotion framework — never advances weak, unstable, or overfit strategies."""
    n = int(metrics["sample_size"])
    net_ret = float(metrics["net_return_pct"])
    sharpe = float(metrics["sharpe_ratio"])
    max_dd = float(metrics["max_drawdown_pct"])
    pf = float(metrics["profit_factor"])
    p_val = float(metrics["bootstrap_p_value"])
    exp = float(metrics["expectancy_per_trade_pct"])
    folds = metrics.get("fold_stability", [])
    pos_folds = sum(1 for f in folds if float(f.get("net_pnl_inr", 0)) > 0)
    n_sectors = len(metrics.get("sector_breakdown", {}))

    if n < 10 or (net_ret < -6.0 and pf < 0.75):
        return "DISABLED", f"Insufficient edge/sample (n={n}, net={net_ret}%, PF={pf}); disabled."

    if (
        n >= 25
        and net_ret > 2.0
        and exp > 0.10
        and sharpe >= 0.45
        and max_dd <= 18.0
        and p_val <= 0.15
        and pos_folds >= max(1, len(folds) // 2 + (1 if len(folds) >= 3 else 0))
        and n_sectors >= 3
    ):
        excess = round(net_ret - benchmark_return_pct, 2)
        return (
            "PAPER_CANDIDATE",
            f"Positive OOS expectancy (+{exp}%/trade, p={p_val}), Sharpe {sharpe}, MaxDD {max_dd}%, {pos_folds}/{len(folds)} positive folds, excess vs benchmark {excess:+.2f}%.",
        )

    if net_ret > 0.0 and sharpe > 0.0:
        return (
            "RESEARCH_CANDIDATE",
            f"Positive net OOS return ({net_ret}%, Sharpe {sharpe}), p={p_val}, {pos_folds}/{len(folds)} positive folds; keep in research/validation.",
        )

    return (
        "UNDERPERFORMING",
        f"Negative net expectancy/Sharpe after Indian costs (net={net_ret}%, Sharpe={sharpe}, p={p_val}).",
    )
