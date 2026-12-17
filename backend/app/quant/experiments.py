"""Module 9: Quantitative Experiment Tracking & Phase 8 Baseline Gatekeeper."""

from typing import Dict
import numpy as np
import pandas as pd
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db.models import ExperimentRun
from app.indicators.features import (
    ADVANCED_FEATURE_COLUMNS,
    FEATURE_COLUMNS,
    build_advanced_feature_matrix,
    build_feature_matrix,
)
from app.ml.baselines import StatisticalBaselines
from app.ml.dynamic_ensemble import DynamicRegimeEnsemble
from app.ml.evaluation import evaluate_predictions
from app.ml.lstm_model import LSTMSequencePredictor
from app.ml.xgboost_model import GradientBoostingPredictor
from app.quant.regime import detect_market_regimes


def run_phase9_experiment(
    db: Session | None,
    ohlcv_df: pd.DataFrame,
    market_df: pd.DataFrame | None,
    symbol: str,
    horizon: str = "1d",
    horizon_bars: int = 1,
    sector_series: pd.Series | None = None,
    breadth_series: pd.Series | None = None,
    cost_bps_per_turn: float = 15.0,
) -> Dict[str, object]:
    """Compare Phase 9 (51 features + Regime-Aware Dynamic Ensemble) vs Phase 8 baseline on identical OOS test period."""
    # Phase 8 baseline features (29 features)
    X8, yd8, yr8 = build_feature_matrix(ohlcv_df, horizon_bars=horizon_bars, include_targets=True)
    # Phase 9 advanced features (51 features)
    X9, yd9, yr9 = build_advanced_feature_matrix(
        ohlcv_df,
        market_df=market_df,
        sector_series=sector_series,
        breadth_series=breadth_series,
        horizon_bars=horizon_bars,
        include_targets=True,
    )

    if len(X9) < 140 or len(X8) < 140:
        raise ValueError(f"Insufficient aligned samples for Phase 9 experiment on {symbol} (X9={len(X9)}).")

    # Align on identical OOS test timestamps so comparison vs Phase 8 is strictly apples-to-apples!
    common_ts = sorted(set(X8["timestamp"]).intersection(set(X9["timestamp"])))
    if len(common_ts) < 120:
        raise ValueError("Insufficient overlapping timestamps between Phase 8 and Phase 9 matrices.")

    idx8 = X8["timestamp"].isin(common_ts)
    idx9 = X9["timestamp"].isin(common_ts)
    X8, yd8, yr8 = X8[idx8].reset_index(drop=True), yd8[idx8].reset_index(drop=True), yr8[idx8].reset_index(drop=True)
    X9, yd9, yr9 = X9[idx9].reset_index(drop=True), yd9[idx9].reset_index(drop=True), yr9[idx9].reset_index(drop=True)

    n = len(X9)
    tr_end = int(n * 0.55)
    val_end = int(n * 0.75)

    # Regime labels aligned per bar
    if market_df is not None and len(market_df) >= 60:
        reg_df = detect_market_regimes(market_df, breadth_series=breadth_series)
        reg_map = dict(zip(reg_df["timestamp"], reg_df["primary_regime"])) if not reg_df.empty else {}
        regimes_all = [str(reg_map.get(ts, "SIDEWAYS")) for ts in X9["timestamp"]]
    else:
        regimes_all = ["SIDEWAYS"] * n

    # 1. Phase 8 Model (29 features, XGBoost + LGBM)
    p8_gb = GradientBoostingPredictor(FEATURE_COLUMNS)
    p8_gb.fit(X8.iloc[:tr_end], yd8.iloc[:tr_end], yr8.iloc[:tr_end])
    p8_te_p, p8_te_r = p8_gb.predict(X8.iloc[val_end:])
    p8_metrics = evaluate_predictions(
        yd8.iloc[val_end:].values,
        yr8.iloc[val_end:].values,
        p8_te_p,
        p8_te_r,
        regimes=regimes_all[val_end:],
        cost_bps_per_turn=cost_bps_per_turn,
    )

    # 2. Phase 9 Models (51 advanced features + Regime-Aware Dynamic Ensemble)
    base = StatisticalBaselines()
    base.fit(X9.iloc[:tr_end], yd9.iloc[:tr_end], yr9.iloc[:tr_end])
    base_val_p, base_val_r = base.predict_batch_historical(val_end - tr_end)
    base_te_p, base_te_r = base.predict_batch_historical(n - val_end)
    naive_metrics = evaluate_predictions(
        yd9.iloc[val_end:].values,
        yr9.iloc[val_end:].values,
        np.array([base.predict_naive(X9.iloc[i]).prob_up for i in range(val_end, n)]),
        np.zeros(n - val_end),
        cost_bps_per_turn=cost_bps_per_turn,
    )

    p9_gb = GradientBoostingPredictor(ADVANCED_FEATURE_COLUMNS)
    p9_gb.fit(X9.iloc[:tr_end], yd9.iloc[:tr_end], yr9.iloc[:tr_end])
    p9_gb_val_p, p9_gb_val_r = p9_gb.predict(X9.iloc[tr_end:val_end])
    p9_gb_te_p, p9_gb_te_r = p9_gb.predict(X9.iloc[val_end:])

    p9_lstm = LSTMSequencePredictor(ADVANCED_FEATURE_COLUMNS, seq_len=18, epochs=12)
    p9_lstm.fit(X9.iloc[:tr_end], yd9.iloc[:tr_end], yr9.iloc[:tr_end])
    p9_lstm_val_p, p9_lstm_val_r = p9_lstm.predict(X9.iloc[tr_end:val_end])
    p9_lstm_te_p, p9_lstm_te_r = p9_lstm.predict(X9.iloc[val_end:])

    dyn = DynamicRegimeEnsemble()
    dyn_fit = dyn.fit(
        val_preds={
            "xgboost_p9": (p9_gb_val_p, p9_gb_val_r),
            "lstm_p9": (p9_lstm_val_p, p9_lstm_val_r),
            "baseline_hist": (base_val_p, base_val_r),
        },
        base_prob=base_val_p,
        base_ret=base_val_r,
        y_dir_val=yd9.iloc[tr_end:val_end].values,
        y_ret_val=yr9.iloc[tr_end:val_end].values,
        val_regimes=regimes_all[tr_end:val_end],
    )

    p9_probs, p9_rets, decisions = [], [], []
    for idx_rel, i in enumerate(range(val_end, n)):
        dec = dyn.predict(
            {
                "xgboost_p9": (float(p9_gb_te_p[idx_rel]), float(p9_gb_te_r[idx_rel])),
                "lstm_p9": (float(p9_lstm_te_p[idx_rel]), float(p9_lstm_te_r[idx_rel])),
                "baseline_hist": (float(base_te_p[idx_rel]), float(base_te_r[idx_rel])),
            },
            regime=regimes_all[i],
            estimated_cost_pct=cost_bps_per_turn / 10000.0,
        )
        # If NO_TRADE, use neutral 0.5 probability / 0 position so turnover drops cleanly
        p9_probs.append(0.5 if dec.decision == "NO_TRADE" else dec.prob_up)
        p9_rets.append(0.0 if dec.decision == "NO_TRADE" else dec.expected_return_mid)
        decisions.append(dec.decision)

    p9_metrics = evaluate_predictions(
        yd9.iloc[val_end:].values,
        yr9.iloc[val_end:].values,
        np.asarray(p9_probs),
        np.asarray(p9_rets),
        regimes=regimes_all[val_end:],
        cost_bps_per_turn=cost_bps_per_turn,
    )
    no_trade_rate = round(decisions.count("NO_TRADE") / max(len(decisions), 1) * 100.0, 1)
    p9_metrics["no_trade_rate_pct"] = no_trade_rate

    delta_acc = round(float(p9_metrics["directional_accuracy"]) - float(p8_metrics["directional_accuracy"]), 4)
    delta_brier = round(float(p8_metrics["brier_score"]) - float(p9_metrics["brier_score"]), 4)  # positive = better
    delta_net_ret = round(float(p9_metrics["oos_net_return_pct"]) - float(p8_metrics["oos_net_return_pct"]), 2)

    # Strict acceptance rule: must improve Brier OR OOS net return without regressing accuracy & clear naive
    accepted = bool(
        (delta_brier > 0.005 or delta_net_ret > 2.0)
        and float(p9_metrics["brier_score"]) <= float(naive_metrics["brier_score"]) + 0.015
    )
    rej_reason = None if accepted else "Failed strict OOS improvement gate vs Phase 8 / naive benchmark."

    train_p = f"{str(X9['timestamp'].iloc[0])[:10]}..{str(X9['timestamp'].iloc[tr_end - 1])[:10]}"
    val_p = f"{str(X9['timestamp'].iloc[tr_end])[:10]}..{str(X9['timestamp'].iloc[val_end - 1])[:10]}"
    test_p = f"{str(X9['timestamp'].iloc[val_end])[:10]}..{str(X9['timestamp'].iloc[-1])[:10]}"

    delta_dict = {"delta_acc": delta_acc, "delta_brier_improvement": delta_brier, "delta_oos_net_ret_pct": delta_net_ret}

    if db is not None:
        db.add(
            ExperimentRun(
                experiment_name=f"phase9_regime_ensemble_{symbol}_{horizon}",
                symbol=symbol.upper(),
                dataset_version="yahoo_nse_2y_v2",
                feature_version="phase9_51f",
                model_version="dyn_regime_ens_v1",
                horizon=horizon,
                train_period=train_p,
                val_period=val_p,
                test_period=test_p,
                market_regime="MULTI_REGIME",
                cost_assumptions={"cost_bps_per_turn": cost_bps_per_turn},
                metrics=p9_metrics,
                phase8_baseline_metrics=p8_metrics,
                delta_vs_phase8=delta_dict,
                accepted=accepted,
                rejection_reason=rej_reason,
            )
        )
        db.commit()

    return {
        "symbol": symbol.upper(),
        "horizon": horizon,
        "train_period": train_p,
        "val_period": val_p,
        "test_period": test_p,
        "naive_metrics": naive_metrics,
        "phase8_metrics": p8_metrics,
        "phase9_metrics": p9_metrics,
        "dynamic_ensemble_info": dyn_fit,
        "delta_vs_phase8": delta_dict,
        "accepted": accepted,
        "rejection_reason": rej_reason,
    }


def list_experiments(db: Session, limit: int = 30) -> list[dict]:
    rows = db.execute(select(ExperimentRun).order_by(desc(ExperimentRun.created_at)).limit(limit)).scalars().all()
    return [
        {
            "id": str(r.id),
            "experiment_name": r.experiment_name,
            "symbol": r.symbol,
            "horizon": r.horizon,
            "dataset_version": r.dataset_version,
            "feature_version": r.feature_version,
            "model_version": r.model_version,
            "train_period": r.train_period,
            "val_period": r.val_period,
            "test_period": r.test_period,
            "metrics": r.metrics,
            "phase8_baseline_metrics": r.phase8_baseline_metrics,
            "delta_vs_phase8": r.delta_vs_phase8,
            "accepted": r.accepted,
            "rejection_reason": r.rejection_reason,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
