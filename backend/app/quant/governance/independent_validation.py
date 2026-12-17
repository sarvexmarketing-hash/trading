"""Phase 13 Module 3: Independent Validation Framework & 6-Dimension Attribution Engine.

CRITICAL GOVERNANCE INVARIANT:
This module NEVER imports strategy scoring functions or parameter selectors.
It consumes only realized trade ledgers, daily portfolio equity curves, and aligned benchmarks.
Unavailable statistical quantities (e.g. DSR/PBO without sufficient trial distributions) are reported
explicitly as UNAVAILABLE rather than fabricated.
"""

from __future__ import annotations

from itertools import combinations
import math
from statistics import NormalDist
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd


_NORM = NormalDist(0.0, 1.0)
_EULER_GAMMA = 0.5772156649015329


def moving_block_bootstrap_ci(
    series_pct: Sequence[float],
    block_size: int = 5,
    n_boot: int = 1500,
    seed: int = 42,
) -> Dict[str, Any]:
    """Deterministic circular moving-block bootstrap CI preserving serial autocorrelation."""
    arr = np.asarray(series_pct, dtype=float)
    n = len(arr)
    if n < 10:
        return {
            "available": False,
            "status": "UNAVAILABLE",
            "reason": f"Insufficient observations (n={n} < 10) for moving-block bootstrap.",
            "ci_low_pct": None,
            "ci_high_pct": None,
            "p_value": None,
        }

    b = max(1, min(block_size, n // 2))
    n_blocks = int(math.ceil(n / b))
    rng = np.random.default_rng(seed)

    # Circularly wrap array so boundary blocks retain equal weight
    wrapped = np.concatenate([arr, arr[:b]])
    boot_means = np.empty(n_boot, dtype=float)
    for k in range(n_boot):
        starts = rng.integers(0, n, size=n_blocks)
        sample_parts = [wrapped[s : s + b] for s in starts]
        sample = np.concatenate(sample_parts)[:n]
        boot_means[k] = float(np.mean(sample))

    return {
        "available": True,
        "status": "COMPUTED",
        "block_size": b,
        "n_boot": n_boot,
        "seed": seed,
        "mean_pct": round(float(np.mean(arr)), 4),
        "ci_low_pct": round(float(np.percentile(boot_means, 2.5)), 4),
        "ci_high_pct": round(float(np.percentile(boot_means, 97.5)), 4),
        "p_value": round(float(np.mean(boot_means <= 0.0)), 4),
    }


def compute_deflated_sharpe_ratio(
    daily_returns: Sequence[float],
    n_trials: int = 1,
    variance_of_trial_sharpes: Optional[float] = None,
) -> Dict[str, Any]:
    """Bailey & Lopez de Prado (2014) Deflated Sharpe Ratio correcting for skew, kurtosis & multiple testing."""
    r = np.asarray(daily_returns, dtype=float)
    r = r[np.isfinite(r)]
    t_len = len(r)
    if t_len < 30:
        return {"available": False, "status": "UNAVAILABLE", "reason": f"Too few daily return observations (T={t_len} < 30).", "dsr": None}

    std_d = float(np.std(r, ddof=1))
    if std_d <= 1e-10:
        return {"available": False, "status": "UNAVAILABLE", "reason": "Zero return volatility.", "dsr": None}

    mean_d = float(np.mean(r))
    sr_daily = mean_d / std_d
    z = (r - mean_d) / std_d
    skew = float(np.mean(z ** 3))
    kurt = float(np.mean(z ** 4))  # total kurtosis (~3 for normal)

    if n_trials <= 1:
        sr_zero_daily = 0.0
    elif variance_of_trial_sharpes is None or variance_of_trial_sharpes <= 0.0:
        return {
            "available": False,
            "status": "UNAVAILABLE",
            "reason": "Multi-trial Sharpe variance missing for n_trials > 1; DSR not fabricated.",
            "dsr": None,
        }
    else:
        v_daily = float(variance_of_trial_sharpes) / 252.0  # convert annualized SR variance to daily
        q1 = _NORM.inv_cdf(max(1e-6, min(1.0 - 1e-6, 1.0 - (1.0 / n_trials))))
        q2 = _NORM.inv_cdf(max(1e-6, min(1.0 - 1e-6, 1.0 - (1.0 / (n_trials * math.e)))))
        sr_zero_daily = math.sqrt(max(0.0, v_daily)) * ((1.0 - _EULER_GAMMA) * q1 + _EULER_GAMMA * q2)

    denom_sq = 1.0 - (skew * sr_daily) + (((kurt - 1.0) / 4.0) * (sr_daily ** 2))
    if denom_sq <= 1e-9:
        return {"available": False, "status": "UNAVAILABLE", "reason": "Degenerate higher-moment denominator.", "dsr": None}

    stat = ((sr_daily - sr_zero_daily) * math.sqrt(t_len - 1)) / math.sqrt(denom_sq)
    dsr_prob = _NORM.cdf(stat)
    return {
        "available": True,
        "status": "COMPUTED",
        "t_observations": t_len,
        "n_trials": int(n_trials),
        "observed_sr_annualized": round(sr_daily * math.sqrt(252.0), 3),
        "benchmark_sr0_annualized": round(sr_zero_daily * math.sqrt(252.0), 3),
        "skewness": round(skew, 3),
        "kurtosis": round(kurt, 3),
        "dsr_probability": round(float(dsr_prob), 4),
        "deflated_sharpe_significant_95": bool(dsr_prob >= 0.95),
    }


def compute_cscv_pbo(
    trial_daily_returns_matrix: Optional[np.ndarray],
    n_slices: int = 8,
) -> Dict[str, Any]:
    """Bailey et al. (2016) Combinatorially Symmetric Cross-Validation Probability of Backtest Overfitting."""
    if trial_daily_returns_matrix is None:
        return {"available": False, "status": "UNAVAILABLE", "reason": "No multi-trial return matrix persisted for CSCV.", "pbo": None}

    mat = np.asarray(trial_daily_returns_matrix, dtype=float)
    if mat.ndim != 2:
        return {"available": False, "status": "UNAVAILABLE", "reason": "Invalid matrix dimensions.", "pbo": None}

    t_obs, m_trials = mat.shape
    if m_trials < 4 or t_obs < 80 or n_slices % 2 != 0:
        return {
            "available": False,
            "status": "UNAVAILABLE",
            "reason": f"Insufficient trials/bars for CSCV (T={t_obs}, M={m_trials}).",
            "pbo": None,
        }

    chunks = np.array_split(mat, n_slices, axis=0)
    slice_indices = list(range(n_slices))
    half = n_slices // 2

    logits: List[float] = []
    overfit_count = 0
    total_combos = 0

    for is_combo in combinations(slice_indices, half):
        oos_combo = [i for i in slice_indices if i not in is_combo]
        is_mat = np.vstack([chunks[i] for i in is_combo])
        oos_mat = np.vstack([chunks[i] for i in oos_combo])

        is_std = np.std(is_mat, axis=0)
        oos_std = np.std(oos_mat, axis=0)
        is_sr = np.where(is_std > 1e-10, np.mean(is_mat, axis=0) / is_std, -999.0)
        oos_sr = np.where(oos_std > 1e-10, np.mean(oos_mat, axis=0) / oos_std, -999.0)

        best_idx = int(np.argmax(is_sr))
        # Relative rank of IS-winner inside OOS (1..M)
        order = np.argsort(oos_sr)
        ranks = np.empty_like(order, dtype=float)
        ranks[order] = np.arange(1, m_trials + 1, dtype=float)
        omega = float(ranks[best_idx]) / (m_trials + 1.0)
        omega = max(0.01, min(0.99, omega))
        logit_val = math.log(omega / (1.0 - omega))
        logits.append(logit_val)
        total_combos += 1
        if logit_val <= 0.0:
            overfit_count += 1

    pbo = overfit_count / max(1, total_combos)
    return {
        "available": True,
        "status": "COMPUTED",
        "n_slices": n_slices,
        "n_trials_evaluated": m_trials,
        "n_combinations": total_combos,
        "pbo": round(float(pbo), 4),
        "median_logit": round(float(np.median(logits)), 4),
    }


def compute_benchmark_curve_metrics(
    name: str,
    dates_and_closes: Optional[pd.DataFrame],
    start_date: str,
    end_date: str,
    initial_capital: float = 1_000_000.0,
) -> Dict[str, Any]:
    """Compute strictly aligned benchmark stats over identical [start_date, end_date] window."""
    if dates_and_closes is None or dates_and_closes.empty:
        return {
            "name": name,
            "available": False,
            "status": "UNAVAILABLE",
            "reason": "Benchmark series unavailable in DB.",
        }

    df = dates_and_closes.copy()
    df["d_str"] = pd.to_datetime(df["timestamp"]).dt.date.astype(str)
    sub = df[(df["d_str"] >= start_date) & (df["d_str"] <= end_date)].sort_values("d_str").reset_index(drop=True)
    if len(sub) < 5:
        return {
            "name": name,
            "available": False,
            "status": "UNAVAILABLE",
            "reason": f"Fewer than 5 aligned bars ({len(sub)}) in [{start_date}..{end_date}].",
        }

    closes = sub["close"].astype(float).values
    eq = (closes / closes[0]) * initial_capital
    d_rets = np.diff(eq) / np.where(eq[:-1] > 0, eq[:-1], 1.0)
    peaks = np.maximum.accumulate(eq)
    dds = (peaks - eq) / np.where(peaks > 0, peaks, 1.0)
    max_dd_pct = float(np.max(dds) * 100.0)

    # Drawdown duration (longest uninterrupted bars below prior peak)
    max_dd_dur = 0
    cur_dur = 0
    for is_uw in (eq < peaks - 1e-6):
        if is_uw:
            cur_dur += 1
            max_dd_dur = max(max_dd_dur, cur_dur)
        else:
            cur_dur = 0

    years = max(0.25, len(sub) / 252.0)
    net_ret_pct = ((eq[-1] - initial_capital) / initial_capital) * 100.0
    cagr_pct = (((eq[-1] / initial_capital) ** (1.0 / years)) - 1.0) * 100.0
    ann_vol = float(np.std(d_rets, ddof=1) * math.sqrt(252.0) * 100.0) if len(d_rets) > 1 else 0.0
    std_d = float(np.std(d_rets, ddof=1)) if len(d_rets) > 1 else 0.0
    down = d_rets[d_rets < 0]
    down_std = float(np.std(down, ddof=1)) if len(down) > 1 else 0.0
    sharpe = (float(np.mean(d_rets)) / std_d) * math.sqrt(252.0) if std_d > 1e-10 else 0.0
    sortino = (float(np.mean(d_rets)) / down_std) * math.sqrt(252.0) if down_std > 1e-10 else 0.0
    calmar = (cagr_pct / max_dd_pct) if max_dd_pct > 1e-6 else 0.0

    return {
        "name": name,
        "available": True,
        "status": "ALIGNED",
        "start_date": sub["d_str"].iloc[0],
        "end_date": sub["d_str"].iloc[-1],
        "bars": int(len(sub)),
        "net_return_pct": round(net_ret_pct, 2),
        "cagr_pct": round(cagr_pct, 2),
        "annualized_vol_pct": round(ann_vol, 2),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "drawdown_duration_bars": int(max_dd_dur),
        "sharpe_ratio": round(sharpe, 2),
        "sortino_ratio": round(sortino, 2),
        "calmar_ratio": round(calmar, 2),
        "exposure_pct": 100.0,
    }


def evaluate_trades_independently(
    strategy_name: str,
    trades: List[Dict[str, Any]],
    equity_curve: List[Dict[str, Any]],
    aligned_benchmarks: Dict[str, Dict[str, Any]],
    initial_capital: float = 1_000_000.0,
    n_trials_tested: int = 27,
    trial_sharpes: Optional[List[float]] = None,
    trial_returns_matrix: Optional[np.ndarray] = None,
    min_trades: int = 30,
    min_oos_bars: int = 252,
    seed: int = 42,
) -> Dict[str, Any]:
    """Independent post-hoc validation & 6-dimension attribution report."""
    n_tr = len(trades)
    n_bars = len(equity_curve)
    sufficient = n_tr >= min_trades and n_bars >= min_oos_bars

    if n_bars < 5:
        return {
            "strategy_name": strategy_name,
            "sample_sufficiency": {"sufficient": False, "trades": n_tr, "bars": n_bars, "min_trades": min_trades, "min_oos_bars": min_oos_bars},
            "metrics": {},
            "iid_bootstrap": {"available": False, "status": "UNAVAILABLE"},
            "block_bootstrap": {"available": False, "status": "UNAVAILABLE"},
            "deflated_sharpe": {"available": False, "status": "UNAVAILABLE"},
            "pbo_cscv": {"available": False, "status": "UNAVAILABLE"},
            "benchmarks": aligned_benchmarks,
            "attribution": {},
        }

    eq = np.asarray([float(p["equity"]) for p in equity_curve], dtype=float)
    d_rets = np.diff(eq) / np.where(eq[:-1] > 0, eq[:-1], 1.0)
    peaks = np.maximum.accumulate(eq)
    dds = (peaks - eq) / np.where(peaks > 0, peaks, 1.0)
    max_dd_pct = float(np.max(dds) * 100.0)

    max_dd_dur = 0
    cur_dur = 0
    for is_uw in (eq < peaks - 1e-6):
        if is_uw:
            cur_dur += 1
            max_dd_dur = max(max_dd_dur, cur_dur)
        else:
            cur_dur = 0

    years = max(0.25, n_bars / 252.0)
    final_eq = float(eq[-1])
    net_ret_pct = ((final_eq - initial_capital) / initial_capital) * 100.0
    cagr_pct = (((max(1.0, final_eq) / initial_capital) ** (1.0 / years)) - 1.0) * 100.0
    std_d = float(np.std(d_rets, ddof=1)) if len(d_rets) > 1 else 0.0
    ann_vol_pct = std_d * math.sqrt(252.0) * 100.0
    down = d_rets[d_rets < 0]
    down_std = float(np.std(down, ddof=1)) if len(down) > 1 else 0.0
    sharpe = (float(np.mean(d_rets)) / std_d) * math.sqrt(252.0) if std_d > 1e-10 else 0.0
    sortino = (float(np.mean(d_rets)) / down_std) * math.sqrt(252.0) if down_std > 1e-10 else 0.0
    calmar = (cagr_pct / max_dd_pct) if max_dd_pct > 1e-6 else 0.0

    trade_rets = [float(t["net_return_pct"]) for t in trades]
    wins = [r for r in trade_rets if r > 0]
    losses = [r for r in trade_rets if r <= 0]
    win_rate = (len(wins) / max(1, n_tr)) * 100.0 if n_tr else 0.0
    gross_wins = sum(wins)
    gross_losses = abs(sum(losses))
    pf = (gross_wins / gross_losses) if gross_losses > 1e-9 else (2.5 if gross_wins > 0 else 0.0)

    tot_gross = sum(float(t["gross_pnl_inr"]) for t in trades)
    tot_brok_stat = sum(float(t["brokerage_inr"]) + float(t["statutory_charges_inr"]) for t in trades)
    tot_slip = sum(float(t["slippage_inr"]) for t in trades)
    tot_net = sum(float(t["net_pnl_inr"]) for t in trades)
    tot_notional = sum(float(t["entry_price"]) * int(t["quantity"]) * 2.0 for t in trades)

    # IID bootstrap over trades + Circular Block Bootstrap over daily equity returns & trades
    iid_boot = moving_block_bootstrap_ci(trade_rets, block_size=1, n_boot=1500, seed=seed)
    block_boot_trades = moving_block_bootstrap_ci(trade_rets, block_size=5, n_boot=1500, seed=seed + 1)
    block_boot_daily = moving_block_bootstrap_ci((d_rets * 100.0).tolist(), block_size=5, n_boot=1500, seed=seed + 2)

    var_sr = float(np.var(trial_sharpes, ddof=1)) if (trial_sharpes and len(trial_sharpes) >= 4) else None
    dsr_res = compute_deflated_sharpe_ratio(d_rets, n_trials=n_trials_tested, variance_of_trial_sharpes=var_sr)
    pbo_res = compute_cscv_pbo(trial_returns_matrix, n_slices=8)

    nifty_net = aligned_benchmarks.get("NIFTY50", {}).get("net_return_pct")
    ew_net = aligned_benchmarks.get("EW_UNIVERSE", {}).get("net_return_pct")

    # 6-Dimension Attribution
    sec_pnl: Dict[str, float] = {}
    sector_pnl: Dict[str, float] = {}
    exit_pnl: Dict[str, Dict[str, Any]] = {}
    reg_pnl: Dict[str, Dict[str, Any]] = {}
    for t in trades:
        sym = str(t["symbol"])
        sec = str(t["sector"])
        ex_r = str(t["exit_reason"])
        reg = str(t["regime"])
        npnl = float(t["net_pnl_inr"])

        sec_pnl[sym] = sec_pnl.get(sym, 0.0) + npnl
        sector_pnl[sec] = sector_pnl.get(sec, 0.0) + npnl

        er = exit_pnl.setdefault(ex_r, {"trades": 0, "net_pnl_inr": 0.0})
        er["trades"] += 1
        er["net_pnl_inr"] += npnl

        rg = reg_pnl.setdefault(reg, {"trades": 0, "net_pnl_inr": 0.0})
        rg["trades"] += 1
        rg["net_pnl_inr"] += npnl

    denom = abs(tot_net) if abs(tot_net) > 1.0 else 1.0
    security_attr = [
        {
            "symbol": k,
            "net_pnl_inr": round(v, 2),
            "share_of_net_pnl_pct": round((v / denom) * 100.0, 2),
        }
        for k, v in sorted(sec_pnl.items(), key=lambda x: x[1], reverse=True)
    ]
    sector_attr = [
        {"sector": k, "net_pnl_inr": round(v, 2), "share_of_net_pnl_pct": round((v / denom) * 100.0, 2)}
        for k, v in sorted(sector_pnl.items(), key=lambda x: x[1], reverse=True)
    ]
    for d in exit_pnl.values():
        d["net_pnl_inr"] = round(d["net_pnl_inr"], 2)
    for d in reg_pnl.values():
        d["net_pnl_inr"] = round(d["net_pnl_inr"], 2)

    return {
        "strategy_name": strategy_name,
        "sample_sufficiency": {
            "sufficient": sufficient,
            "trades": n_tr,
            "bars": n_bars,
            "min_trades": min_trades,
            "min_oos_bars": min_oos_bars,
        },
        "metrics": {
            "net_return_pct": round(net_ret_pct, 2),
            "gross_return_pct": round((tot_gross / initial_capital) * 100.0, 2),
            "cagr_pct": round(cagr_pct, 2),
            "annualized_vol_pct": round(ann_vol_pct, 2),
            "sharpe_ratio": round(sharpe, 2),
            "sortino_ratio": round(sortino, 2),
            "calmar_ratio": round(calmar, 2),
            "max_drawdown_pct": round(max_dd_pct, 2),
            "drawdown_duration_bars": int(max_dd_dur),
            "turnover_pct": round((tot_notional / initial_capital) * 100.0, 1),
            "win_rate_pct": round(win_rate, 2),
            "profit_factor": round(pf, 2),
            "total_costs_inr": round(tot_brok_stat, 2),
            "total_slippage_inr": round(tot_slip, 2),
            "excess_vs_nifty50_pct": round(net_ret_pct - float(nifty_net), 2) if nifty_net is not None else None,
            "excess_vs_ew_universe_pct": round(net_ret_pct - float(ew_net), 2) if ew_net is not None else None,
            "excess_vs_cash_zero_pct": round(net_ret_pct, 2),
        },
        "iid_bootstrap_trades": iid_boot,
        "block_bootstrap_trades": block_boot_trades,
        "block_bootstrap_daily": block_boot_daily,
        "deflated_sharpe": dsr_res,
        "pbo_cscv": pbo_res,
        "benchmarks": aligned_benchmarks,
        "attribution": {
            "security_contribution": security_attr[:15],
            "top_3_security_share_pct": round(sum(x["net_pnl_inr"] for x in security_attr[:3]) / denom * 100.0, 2) if security_attr else 0.0,
            "top_1_security_share_pct": round(security_attr[0]["net_pnl_inr"] / denom * 100.0, 2) if security_attr else 0.0,
            "sector_contribution": sector_attr,
            "entry_exit_contribution": exit_pnl,
            "regime_contribution": reg_pnl,
            "transaction_cost_drag_inr": round(tot_brok_stat, 2),
            "transaction_cost_drag_pct_of_gross": round((tot_brok_stat / max(1.0, abs(tot_gross))) * 100.0, 2),
            "slippage_drag_inr": round(tot_slip, 2),
            "slippage_drag_pct_of_gross": round((tot_slip / max(1.0, abs(tot_gross))) * 100.0, 2),
        },
    }
