"""Out-of-sample model evaluation, calibration diagnostics, regime breakdown, and drift monitoring."""

from typing import Dict, List, Optional
import numpy as np
from sklearn.metrics import (
    brier_score_loss,
    f1_score,
    log_loss,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    recall_score,
    roc_auc_score,
)


def compute_calibration_bins(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 5) -> List[Dict[str, float | int]]:
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    rows: List[Dict[str, float | int]] = []
    for i in range(n_bins):
        mask = (y_prob >= bins[i]) & (y_prob < bins[i + 1] if i < n_bins - 1 else y_prob <= bins[i + 1])
        cnt = int(np.sum(mask))
        if cnt > 0:
            rows.append(
                {
                    "bin": f"{int(bins[i]*100)}-{int(bins[i+1]*100)}%",
                    "count": cnt,
                    "mean_predicted_prob": round(float(np.mean(y_prob[mask])), 4),
                    "actual_positive_rate": round(float(np.mean(y_true[mask])), 4),
                }
            )
    return rows


def compute_ece(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> float:
    """Expected Calibration Error (ECE)."""
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y_true)
    if n == 0:
        return 0.0
    for i in range(n_bins):
        mask = (y_prob >= bins[i]) & (y_prob < bins[i + 1] if i < n_bins - 1 else y_prob <= bins[i + 1])
        if np.any(mask):
            acc = float(np.mean(y_true[mask]))
            conf = float(np.mean(y_prob[mask]))
            ece += (np.sum(mask) / n) * abs(acc - conf)
    return float(ece)


def evaluate_predictions(
    y_dir_true: np.ndarray,
    y_ret_true: np.ndarray,
    prob_up: np.ndarray,
    pred_ret: np.ndarray,
    regimes: Optional[List[str]] = None,
    cost_bps_per_turn: float = 15.0,
) -> Dict[str, object]:
    """Compute rigorous directional, probabilistic, calibration, error, and OOS return metrics."""
    y_dir = y_dir_true.astype(int)
    p = np.clip(prob_up.astype(float), 1e-5, 1.0 - 1e-5)
    pred_dir = (p >= 0.5).astype(int)

    dir_acc = float(np.mean(pred_dir == y_dir)) if len(y_dir) else 0.0
    prec = float(precision_score(y_dir, pred_dir, zero_division=0))
    rec = float(recall_score(y_dir, pred_dir, zero_division=0))
    f1 = float(f1_score(y_dir, pred_dir, zero_division=0))
    brier = float(brier_score_loss(y_dir, p)) if len(y_dir) else 0.25
    ll = float(log_loss(y_dir, p, labels=[0, 1])) if len(y_dir) else 0.693
    ece = compute_ece(y_dir, p)
    mae = float(mean_absolute_error(y_ret_true, pred_ret)) if len(y_ret_true) else 0.0
    rmse = float(np.sqrt(mean_squared_error(y_ret_true, pred_ret))) if len(y_ret_true) else 0.0

    try:
        auc = float(roc_auc_score(y_dir, p)) if len(np.unique(y_dir)) > 1 else 0.5
    except Exception:
        auc = 0.5

    # Directional strategy return (long if p > 0.52, short if p < 0.48, flat in neutral band)
    pos = np.where(p > 0.52, 1.0, np.where(p < 0.48, -1.0, 0.0))
    turnover_arr = np.abs(np.diff(pos, prepend=0.0))
    raw_rets = pos * y_ret_true
    net_rets = raw_rets - turnover_arr * (cost_bps_per_turn / 10000.0)

    std = float(np.std(net_rets))
    sharpe = float((np.mean(net_rets) / std) * np.sqrt(252.0)) if std > 1e-8 else 0.0
    downside = net_rets[net_rets < 0]
    down_std = float(np.std(downside)) if len(downside) > 1 else 0.0
    sortino = float((np.mean(net_rets) / down_std) * np.sqrt(252.0)) if down_std > 1e-8 else 0.0

    eq_curve = np.cumprod(1.0 + np.clip(net_rets, -0.5, 0.5)) if len(net_rets) else np.array([1.0])
    roll_max = np.maximum.accumulate(eq_curve)
    max_dd_pct = float(np.max((roll_max - eq_curve) / np.maximum(roll_max, 1e-9)) * 100.0)

    active_mask = pos != 0.0
    active_rets = net_rets[active_mask]
    gross_wins = float(np.sum(active_rets[active_rets > 0])) if len(active_rets) else 0.0
    gross_losses = float(np.abs(np.sum(active_rets[active_rets < 0]))) if len(active_rets) else 0.0
    profit_factor = round(gross_wins / gross_losses, 2) if gross_losses > 1e-9 else (99.0 if gross_wins > 0 else 0.0)
    num_trades = int(np.sum(turnover_arr > 0))
    total_turnover = round(float(np.sum(turnover_arr)), 2)
    active_acc = round(float(np.mean(pred_dir[active_mask] == y_dir[active_mask])), 4) if int(np.sum(active_mask)) > 0 else None

    oos_raw_cum = float((np.prod(1.0 + np.clip(raw_rets, -0.5, 0.5)) - 1.0) * 100.0) if len(raw_rets) else 0.0
    oos_net_cum = float((eq_curve[-1] - 1.0) * 100.0) if len(net_rets) else 0.0

    metrics: Dict[str, object] = {
        "directional_accuracy": round(dir_acc, 4),
        "active_directional_accuracy": active_acc,
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1_score": round(f1, 4),
        "roc_auc": round(auc, 4),
        "brier_score": round(brier, 4),
        "log_loss": round(ll, 4),
        "ece": round(ece, 4),
        "mae": round(mae, 6),
        "return_rmse": round(rmse, 6),
        "raw_signal_sharpe": round(sharpe, 4),
        "sortino_ratio": round(sortino, 4),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "profit_factor": profit_factor,
        "turnover": total_turnover,
        "num_trades": num_trades,
        "oos_raw_return_pct": round(oos_raw_cum, 2),
        "oos_net_return_pct": round(oos_net_cum, 2),
        "calibration_bins": compute_calibration_bins(y_dir, p, n_bins=5),
        "sample_count": int(len(y_dir)),
    }

    if regimes and len(regimes) == len(y_dir):
        regime_map: Dict[str, dict] = {}
        reg_arr = np.array(regimes)
        for reg_name in sorted(set(regimes)):
            mask = reg_arr == reg_name
            if int(np.sum(mask)) >= 5:
                regime_map[reg_name] = {
                    "count": int(np.sum(mask)),
                    "directional_accuracy": round(float(np.mean(pred_dir[mask] == y_dir[mask])), 4),
                    "brier_score": round(float(brier_score_loss(y_dir[mask], p[mask])), 4),
                }
        metrics["by_regime"] = regime_map

    return metrics


def compute_psi(expected: np.ndarray, actual: np.ndarray, bins: int = 10) -> float:
    """Population Stability Index (PSI) for feature / prediction drift detection."""
    if len(expected) < 10 or len(actual) < 5:
        return 0.0
    quantiles = np.linspace(0, 100, bins + 1)
    breakpoints = np.percentile(expected, quantiles)
    breakpoints[0] = -np.inf
    breakpoints[-1] = np.inf

    exp_counts, _ = np.histogram(expected, bins=breakpoints)
    act_counts, _ = np.histogram(actual, bins=breakpoints)

    exp_pct = np.clip(exp_counts / max(len(expected), 1), 1e-4, 1.0)
    act_pct = np.clip(act_counts / max(len(actual), 1), 1e-4, 1.0)
    psi = float(np.sum((act_pct - exp_pct) * np.log(act_pct / exp_pct)))
    return round(max(0.0, psi), 4)
