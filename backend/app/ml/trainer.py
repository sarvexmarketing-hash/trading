"""Chronological Walk-Forward Training Pipeline & MLflow Experiment Tracking."""

from datetime import datetime
import json
from pathlib import Path
from typing import Dict, Tuple

try:
    import mlflow
except ImportError:  # pragma: no cover - optional on serverless
    mlflow = None  # type: ignore
import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.models import MLModel, ModelVersion
from app.indicators.features import FEATURE_COLUMNS, build_feature_matrix
from app.market_data.calendar import UTC
from app.ml.baselines import StatisticalBaselines
from app.ml.ensemble import CalibratedEnsemble
from app.ml.evaluation import compute_psi, evaluate_predictions
from app.ml.lstm_model import LSTMSequencePredictor
from app.ml.transformer_model import TransformerPredictor
from app.ml.xgboost_model import GradientBoostingPredictor

logger = get_logger(__name__)

HORIZON_BARS: Dict[str, int] = {
    "15m": 1,
    "1h": 1,
    "1d": 1,
    "5d": 5,
    "10d": 10,
}


def train_models_for_horizon(
    ohlcv_df: pd.DataFrame,
    symbol: str,
    horizon: str = "1d",
    artifact_root: str | None = None,
    db: Session | None = None,
) -> Dict[str, object]:
    """Train Baselines, XGBoost/LGBM, LSTM, Transformer, and Calibrated Ensemble chronologically."""
    settings = get_settings()
    base_dir = Path(artifact_root or settings.MODEL_ARTIFACT_DIR) / symbol.upper() / horizon
    base_dir.mkdir(parents=True, exist_ok=True)

    horizon_bars = HORIZON_BARS.get(horizon, 1)
    X_all, y_dir_all, y_ret_all = build_feature_matrix(ohlcv_df, horizon_bars=horizon_bars, include_targets=True)

    if len(X_all) < 120:
        raise ValueError(f"Insufficient history ({len(X_all)} usable rows) to train models for {symbol} ({horizon}).")

    # Strict chronological split: 60% train, 20% validation, 20% out-of-sample test
    n = len(X_all)
    tr_end = int(n * 0.60)
    val_end = int(n * 0.80)

    X_train, y_dir_tr, y_ret_tr = X_all.iloc[:tr_end], y_dir_all.iloc[:tr_end], y_ret_all.iloc[:tr_end]
    X_val, y_dir_val, y_ret_val = X_all.iloc[tr_end:val_end], y_dir_all.iloc[tr_end:val_end], y_ret_all.iloc[tr_end:val_end]
    X_test, y_dir_te, y_ret_te = X_all.iloc[val_end:], y_dir_all.iloc[val_end:], y_ret_all.iloc[val_end:]

    # 1. Statistical Baselines
    baseline = StatisticalBaselines()
    baseline.fit(X_train, y_dir_tr, y_ret_tr)
    base_val_p, base_val_r = baseline.predict_batch_historical(len(X_val))
    base_te_p, base_te_r = baseline.predict_batch_historical(len(X_test))

    # 2. Model A: XGBoost + LightGBM
    xgb_model = GradientBoostingPredictor(FEATURE_COLUMNS)
    xgb_model.fit(X_train, y_dir_tr, y_ret_tr, X_val, y_dir_val)
    xgb_val_p, xgb_val_r = xgb_model.predict(X_val)
    xgb_te_p, xgb_te_r = xgb_model.predict(X_test)

    # 3. Model B: PyTorch LSTM/GRU
    lstm_model = LSTMSequencePredictor(FEATURE_COLUMNS, seq_len=20, epochs=15)
    lstm_model.fit(X_train, y_dir_tr, y_ret_tr)
    lstm_val_p, lstm_val_r = lstm_model.predict(X_val)
    lstm_te_p, lstm_te_r = lstm_model.predict(X_test)

    # 4. Model C: PyTorch Temporal Transformer
    tf_model = TransformerPredictor(FEATURE_COLUMNS, seq_len=20, epochs=14)
    tf_model.fit(X_train, y_dir_tr, y_ret_tr)
    tf_val_p, tf_val_r = tf_model.predict(X_val)
    tf_te_p, tf_te_r = tf_model.predict(X_test)

    # 5. Calibrated Validation-Weighted Ensemble
    ensemble = CalibratedEnsemble()
    val_reports = ensemble.fit_on_validation(
        val_model_preds={
            "xgboost": (xgb_val_p, xgb_val_r),
            "lstm": (lstm_val_p, lstm_val_r),
            "transformer": (tf_val_p, tf_val_r),
        },
        baseline_prob=base_val_p,
        baseline_ret=base_val_r,
        y_dir_val=y_dir_val.values,
        y_ret_val=y_ret_val.values,
    )

    # Evaluate Out-Of-Sample (Test Set — strictly untouched during fitting & calibration)
    ens_te_probs = []
    ens_te_rets = []
    for i in range(len(X_test)):
        comp = {
            "xgboost": (float(xgb_te_p[i]), float(xgb_te_r[i])),
            "lstm": (float(lstm_te_p[i]), float(lstm_te_r[i])),
            "transformer": (float(tf_te_p[i]), float(tf_te_r[i])),
            "baseline": (float(base_te_p[i]), float(base_te_r[i])),
        }
        out = ensemble.predict_single(comp, sentiment_adj=0.5, atr_pct=float(X_test.iloc[i]["atr_pct"]))
        ens_te_probs.append(out.prob_up)
        ens_te_rets.append(out.expected_return_mid)

    oos_reports = {
        "baseline": evaluate_predictions(y_dir_te.values, y_ret_te.values, base_te_p, base_te_r),
        "xgboost": evaluate_predictions(y_dir_te.values, y_ret_te.values, xgb_te_p, xgb_te_r),
        "lstm": evaluate_predictions(y_dir_te.values, y_ret_te.values, lstm_te_p, lstm_te_r),
        "transformer": evaluate_predictions(y_dir_te.values, y_ret_te.values, tf_te_p, tf_te_r),
        "ensemble": evaluate_predictions(
            y_dir_te.values,
            y_ret_te.values,
            np.asarray(ens_te_probs),
            np.asarray(ens_te_rets),
        ),
    }

    # Drift baseline stats (PSI between Train and OOS Test key features)
    drift_metrics = {
        "rsi_psi": compute_psi(X_train["rsi_14_norm"].values, X_test["rsi_14_norm"].values),
        "vol_psi": compute_psi(X_train["hist_vol_20"].values, X_test["hist_vol_20"].values),
        "ret_psi": compute_psi(X_train["ret_5"].values, X_test["ret_5"].values),
    }

    # Save artifacts
    xgb_path = str(base_dir / "xgboost.joblib")
    lstm_path = str(base_dir / "lstm.pt")
    tf_path = str(base_dir / "transformer.pt")
    ens_path = str(base_dir / "ensemble.joblib")
    meta_path = str(base_dir / "metadata.json")

    xgb_model.save(xgb_path)
    lstm_model.save(lstm_path)
    tf_model.save(tf_path)
    ensemble.save(ens_path)

    version_tag = f"{symbol.upper()}_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S_%f')[:19]}"
    metadata = {
        "symbol": symbol.upper(),
        "horizon": horizon,
        "version": version_tag,
        "trained_at": datetime.now(UTC).isoformat(),
        "train_rows": len(X_train),
        "val_rows": len(X_val),
        "test_rows": len(X_test),
        "ensemble_weights": ensemble.weights,
        "validation_metrics": val_reports,
        "oos_metrics": oos_reports,
        "drift_metrics": drift_metrics,
        "baseline_hist_mean_ret": baseline.hist_mean_ret,
        "baseline_hist_pos_rate": baseline.hist_pos_rate,
    }
    Path(meta_path).write_text(json.dumps(metadata, indent=2))

    # Track in MLflow when installed
    mlflow_run_id = None
    if mlflow is not None:
        try:
            mlflow.set_tracking_uri(settings.MLFLOW_TRACKING_URI)
            mlflow.set_experiment(f"aegisquant_{horizon}")
            with mlflow.start_run(run_name=f"{symbol.upper()}_{horizon}_{version_tag}") as run:
                mlflow_run_id = run.info.run_id
                mlflow.log_params({"symbol": symbol.upper(), "horizon": horizon, "train_rows": len(X_train)})
                ens_oos = oos_reports["ensemble"]
                mlflow.log_metrics({
                    "oos_dir_acc": ens_oos["directional_accuracy"],
                    "oos_brier": ens_oos["brier_score"],
                    "oos_roc_auc": ens_oos["roc_auc"],
                    "oos_ece": ens_oos["ece"],
                    "oos_raw_sharpe": ens_oos["raw_signal_sharpe"],
                })
        except Exception as exc:
            logger.warning(f"MLflow logging skipped: {exc}")

    metadata["mlflow_run_id"] = mlflow_run_id

    if db is not None:
        _persist_model_versions(db, metadata, base_dir)

    return metadata


def _persist_model_versions(db: Session, metadata: dict, base_dir: Path) -> None:
    model_defs = [
        ("xgboost_gbdt", "xgboost", "XGBoost + LightGBM Tabular Classifier & Regressor", str(base_dir / "xgboost.joblib")),
        ("lstm_gru_seq", "lstm", "PyTorch 2-layer GRU Sequence Forecaster", str(base_dir / "lstm.pt")),
        ("temporal_transformer", "transformer", "PyTorch Causal Temporal Transformer + Regime Head", str(base_dir / "transformer.pt")),
        ("statistical_baseline", "baseline", "Historical Return & ARIMA Statistical Benchmark", str(base_dir / "metadata.json")),
        ("calibrated_ensemble", "ensemble", "Validation-Weighted Calibrated Multi-Model Ensemble", str(base_dir / "ensemble.joblib")),
    ]
    key_map = {
        "xgboost_gbdt": "xgboost",
        "lstm_gru_seq": "lstm",
        "temporal_transformer": "transformer",
        "statistical_baseline": "baseline",
        "calibrated_ensemble": "ensemble",
    }

    base_brier = metadata["oos_metrics"]["baseline"]["brier_score"]
    for name, family, desc, artifact_path in model_defs:
        ml_model = db.execute(select(MLModel).where(MLModel.name == name)).scalar_one_or_none()
        if ml_model is None:
            ml_model = MLModel(name=name, family=family, description=desc)
            db.add(ml_model)
            db.flush()

        mkey = key_map[name]
        oos_m = metadata["oos_metrics"].get(mkey, {})
        val_m = metadata["validation_metrics"].get(mkey, oos_m)
        beats = oos_m.get("brier_score", 1.0) <= base_brier if mkey != "baseline" else True

        db.add(
            ModelVersion(
                model_id=ml_model.id,
                version=metadata["version"],
                horizon=metadata["horizon"],
                artifact_path=artifact_path,
                mlflow_run_id=metadata.get("mlflow_run_id"),
                last_evaluated_at=datetime.now(UTC),
                validation_metrics=val_m,
                oos_metrics=oos_m,
                drift_metrics=metadata["drift_metrics"],
                beats_baseline=bool(beats),
                status="production",
            )
        )
    db.commit()
