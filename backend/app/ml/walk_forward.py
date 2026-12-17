"""Walk-Forward Out-of-Sample Model Validation on Genuine Historical Market Data."""

from typing import Dict, List
import numpy as np
import pandas as pd

from app.indicators.features import FEATURE_COLUMNS, build_feature_matrix
from app.ml.baselines import StatisticalBaselines
from app.ml.ensemble import CalibratedEnsemble
from app.ml.evaluation import evaluate_predictions
from app.ml.lstm_model import LSTMSequencePredictor
from app.ml.trainer import HORIZON_BARS
from app.ml.transformer_model import TransformerPredictor
from app.ml.xgboost_model import GradientBoostingPredictor


def classify_market_regime(feat_df: pd.DataFrame) -> List[str]:
    """Causal regime labeling from trailing returns and volatility."""
    regimes: List[str] = []
    for _, row in feat_df.iterrows():
        hv = float(row.get("hist_vol_20", 0.20))
        ret20 = float(row.get("ret_20", 0.0))
        if hv >= 0.28 or ret20 < -0.04:
            regimes.append("BEAR_VOLATILE")
        elif ret20 > 0.03:
            regimes.append("BULL_TREND")
        else:
            regimes.append("SIDEWAYS_RANGE")
    return regimes


def run_walk_forward_validation(
    ohlcv_df: pd.DataFrame,
    symbol: str,
    timeframe: str = "1d",
    horizon: str = "1d",
    n_folds: int = 3,
    data_source: str = "unknown",
) -> Dict[str, object]:
    """Expanding-window walk-forward validation across chronological folds.

    Evaluates Naive, Historical Drift, XGBoost+LGBM, LSTM/GRU, Transformer, and Calibrated Ensemble.
    Separates results by stock, timeframe, horizon, and market regime.
    """
    horizon_bars = HORIZON_BARS.get(horizon, 1)
    X_all, y_dir_all, y_ret_all = build_feature_matrix(ohlcv_df, horizon_bars=horizon_bars, include_targets=True)
    n = len(X_all)
    if n < 150:
        raise ValueError(f"Insufficient history ({n} usable rows) for walk-forward validation on {symbol} ({timeframe}/{horizon}).")

    # Reserve initial 50% for first training fold, split remaining 50% into n_folds OOS evaluation blocks
    init_end = int(n * 0.50)
    fold_size = max(20, (n - init_end) // n_folds)

    collectors: Dict[str, dict] = {
        k: {"probs": [], "rets": []}
        for k in ("baseline_naive", "baseline_hist", "xgboost", "lightgbm", "lstm", "transformer", "ensemble")
    }
    oos_y_dir: List[int] = []
    oos_y_ret: List[float] = []
    oos_regimes: List[str] = []

    for fold in range(n_folds):
        tr_val_end = init_end + fold * fold_size
        test_end = min(n, tr_val_end + fold_size) if fold < n_folds - 1 else n
        if test_end - tr_val_end < 10:
            break

        # Split tr_val into 75% train, 25% validation (strictly prior to OOS test fold!)
        tr_end = int(tr_val_end * 0.75)
        X_tr, yd_tr, yr_tr = X_all.iloc[:tr_end], y_dir_all.iloc[:tr_end], y_ret_all.iloc[:tr_end]
        X_val, yd_val, yr_val = X_all.iloc[tr_end:tr_val_end], y_dir_all.iloc[tr_end:tr_val_end], y_ret_all.iloc[tr_end:tr_val_end]
        X_te, yd_te, yr_te = X_all.iloc[tr_val_end:test_end], y_dir_all.iloc[tr_val_end:test_end], y_ret_all.iloc[tr_val_end:test_end]

        baseline = StatisticalBaselines()
        baseline.fit(X_tr, yd_tr, yr_tr)
        base_val_p, base_val_r = baseline.predict_batch_historical(len(X_val))
        base_te_p, base_te_r = baseline.predict_batch_historical(len(X_te))
        naive_te = [baseline.predict_naive(X_te.iloc[i]) for i in range(len(X_te))]

        gb = GradientBoostingPredictor(FEATURE_COLUMNS)
        gb.fit(X_tr, yd_tr, yr_tr, X_val, yd_val)
        # Individual XGB & LGB OOS predictions
        Xv_val = X_val[FEATURE_COLUMNS].values
        Xv_te = X_te[FEATURE_COLUMNS].values
        xgb_val_p = np.clip(gb.xgb_clf.predict_proba(Xv_val)[:, 1], 0.01, 0.99)
        xgb_val_r = np.clip(gb.xgb_reg.predict(Xv_val), -0.25, 0.25)
        xgb_te_p = np.clip(gb.xgb_clf.predict_proba(Xv_te)[:, 1], 0.01, 0.99)
        xgb_te_r = np.clip(gb.xgb_reg.predict(Xv_te), -0.25, 0.25)
        lgb_te_p = np.clip(gb.lgb_clf.predict_proba(Xv_te)[:, 1], 0.01, 0.99)

        lstm = LSTMSequencePredictor(FEATURE_COLUMNS, seq_len=20, epochs=12)
        lstm.fit(X_tr, yd_tr, yr_tr)
        lstm_val_p, lstm_val_r = lstm.predict(X_val)
        lstm_te_p, lstm_te_r = lstm.predict(X_te)

        tf = TransformerPredictor(FEATURE_COLUMNS, seq_len=20, epochs=12)
        tf.fit(X_tr, yd_tr, yr_tr)
        tf_val_p, tf_val_r = tf.predict(X_val)
        tf_te_p, tf_te_r = tf.predict(X_te)

        ens = CalibratedEnsemble()
        ens.fit_on_validation(
            val_model_preds={
                "xgboost": (xgb_val_p, xgb_val_r),
                "lstm": (lstm_val_p, lstm_val_r),
                "transformer": (tf_val_p, tf_val_r),
            },
            baseline_prob=base_val_p,
            baseline_ret=base_val_r,
            y_dir_val=yd_val.values,
            y_ret_val=yr_val.values,
        )

        ens_p, ens_r = [], []
        for i in range(len(X_te)):
            out = ens.predict_single(
                {
                    "xgboost": (float(xgb_te_p[i]), float(xgb_te_r[i])),
                    "lstm": (float(lstm_te_p[i]), float(lstm_te_r[i])),
                    "transformer": (float(tf_te_p[i]), float(tf_te_r[i])),
                    "baseline": (float(base_te_p[i]), float(base_te_r[i])),
                },
                atr_pct=float(X_te.iloc[i]["atr_pct"]),
            )
            ens_p.append(out.prob_up)
            ens_r.append(out.expected_return_mid)

        collectors["baseline_naive"]["probs"].extend([n_fc.prob_up for n_fc in naive_te])
        collectors["baseline_naive"]["rets"].extend([n_fc.expected_return for n_fc in naive_te])
        collectors["baseline_hist"]["probs"].extend(base_te_p.tolist())
        collectors["baseline_hist"]["rets"].extend(base_te_r.tolist())
        collectors["xgboost"]["probs"].extend(xgb_te_p.tolist())
        collectors["xgboost"]["rets"].extend(xgb_te_r.tolist())
        collectors["lightgbm"]["probs"].extend(lgb_te_p.tolist())
        collectors["lightgbm"]["rets"].extend(xgb_te_r.tolist())
        collectors["lstm"]["probs"].extend(lstm_te_p.tolist())
        collectors["lstm"]["rets"].extend(lstm_te_r.tolist())
        collectors["transformer"]["probs"].extend(tf_te_p.tolist())
        collectors["transformer"]["rets"].extend(tf_te_r.tolist())
        collectors["ensemble"]["probs"].extend(ens_p)
        collectors["ensemble"]["rets"].extend(ens_r)

        oos_y_dir.extend(yd_te.values.tolist())
        oos_y_ret.extend(yr_te.values.tolist())
        oos_regimes.extend(classify_market_regime(X_te))

    y_dir_arr = np.asarray(oos_y_dir, dtype=int)
    y_ret_arr = np.asarray(oos_y_ret, dtype=float)

    model_results: Dict[str, dict] = {}
    for name, vals in collectors.items():
        model_results[name] = evaluate_predictions(
            y_dir_arr,
            y_ret_arr,
            np.asarray(vals["probs"], dtype=float),
            np.asarray(vals["rets"], dtype=float),
            regimes=oos_regimes,
        )

    naive_acc = float(model_results["baseline_naive"]["directional_accuracy"])
    hist_brier = float(model_results["baseline_hist"]["brier_score"])
    hist_acc = float(model_results["baseline_hist"]["directional_accuracy"])

    for name, m in model_results.items():
        m["delta_acc_vs_naive"] = round(float(m["directional_accuracy"]) - naive_acc, 4)
        m["delta_acc_vs_hist"] = round(float(m["directional_accuracy"]) - hist_acc, 4)
        m["delta_brier_vs_hist"] = round(hist_brier - float(m["brier_score"]), 4)
        m["beats_baselines"] = bool(
            float(m["directional_accuracy"]) > max(naive_acc, hist_acc)
            and float(m["brier_score"]) <= hist_brier
        )

    return {
        "symbol": symbol.upper(),
        "timeframe": timeframe,
        "horizon": horizon,
        "data_source": data_source,
        "is_real_market_data": data_source != "demo_nse_fixture",
        "total_samples": int(n),
        "oos_evaluated_samples": int(len(y_dir_arr)),
        "oos_positive_base_rate": round(float(np.mean(y_dir_arr)), 4),
        "folds": n_folds,
        "models": model_results,
    }
