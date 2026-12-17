"""Validation-Weighted Calibrated Ensemble Prediction Engine."""

from dataclasses import dataclass
from typing import Dict, List, Tuple

import joblib
import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

from app.ml.evaluation import evaluate_predictions


@dataclass
class EnsembleOutput:
    prob_up: float
    expected_return_low: float
    expected_return_mid: float
    expected_return_high: float
    predicted_direction: str
    model_agreement: float
    confidence_flag: str  # HIGH | MODERATE | LOW_CONFIDENCE
    component_outputs: Dict[str, dict]
    weights_used: Dict[str, float]


class CalibratedEnsemble:
    """Combines multi-model outputs using validation performance weights + Platt/Isotonic calibration.

    Explicitly compares each model against the statistical baseline on the validation fold.
    Models that do not demonstrate out-of-sample skill relative to baseline are penalized or zero-weighted.
    """

    def __init__(self) -> None:
        self.weights: Dict[str, float] = {}
        self.retained_models: List[str] = []
        self.calibrator: LogisticRegression | IsotonicRegression | None = None
        self.residual_std: float = 0.015
        self.is_fitted = False

    def fit_on_validation(
        self,
        val_model_preds: Dict[str, Tuple[np.ndarray, np.ndarray]],
        baseline_prob: np.ndarray,
        baseline_ret: np.ndarray,
        y_dir_val: np.ndarray,
        y_ret_val: np.ndarray,
    ) -> Dict[str, dict]:
        base_metrics = evaluate_predictions(y_dir_val, y_ret_val, baseline_prob, baseline_ret)
        base_brier = base_metrics["brier_score"]

        model_reports: Dict[str, dict] = {"baseline": base_metrics}
        raw_scores: Dict[str, float] = {}

        for name, (probs, rets) in val_model_preds.items():
            metrics = evaluate_predictions(y_dir_val, y_ret_val, probs, rets)
            # Skill score relative to baseline Brier + directional accuracy bonus
            brier_skill = base_brier - metrics["brier_score"]
            acc_skill = metrics["directional_accuracy"] - base_metrics["directional_accuracy"]
            beats_baseline = (brier_skill > -0.01) and (metrics["directional_accuracy"] >= 0.48)
            metrics["beats_baseline"] = bool(beats_baseline)
            model_reports[name] = metrics

            if beats_baseline:
                score = max(0.05, 0.5 + 3.0 * brier_skill + 1.5 * acc_skill)
                raw_scores[name] = score

        # If no complex model beat baseline, fall back gracefully with low weights + baseline inclusion
        if not raw_scores:
            raw_scores = {name: 1.0 for name in val_model_preds.keys()}
            raw_scores["baseline"] = 1.5
            val_model_preds = {**val_model_preds, "baseline": (baseline_prob, baseline_ret)}

        total = sum(raw_scores.values())
        self.weights = {k: round(v / total, 4) for k, v in raw_scores.items()}
        self.retained_models = list(self.weights.keys())

        # Combine validation predictions to fit probability calibrator (strictly on validation set!)
        ens_prob = np.zeros(len(y_dir_val), dtype=float)
        ens_ret = np.zeros(len(y_dir_val), dtype=float)
        for name, w in self.weights.items():
            p, r = val_model_preds[name]
            ens_prob += w * p
            ens_ret += w * r

        self.residual_std = float(max(0.005, np.std(y_ret_val - ens_ret)))

        if len(np.unique(y_dir_val)) > 1 and len(y_dir_val) >= 25:
            lr = LogisticRegression(C=1.0)
            lr.fit(ens_prob.reshape(-1, 1), y_dir_val.astype(int))
            self.calibrator = lr
        else:
            self.calibrator = None

        self.is_fitted = True
        return model_reports

    def predict_single(
        self,
        component_preds: Dict[str, Tuple[float, float]],
        sentiment_adj: float = 0.5,
        atr_pct: float = 0.015,
    ) -> EnsembleOutput:
        if not self.is_fitted:
            raise RuntimeError("CalibratedEnsemble must be fitted on validation data first.")

        active_weights: Dict[str, float] = {}
        for name, w in self.weights.items():
            if name in component_preds:
                active_weights[name] = w

        if not active_weights:
            active_weights = {k: 1.0 / max(len(component_preds), 1) for k in component_preds}
        else:
            s = sum(active_weights.values())
            active_weights = {k: v / s for k, v in active_weights.items()}

        raw_prob = sum(active_weights[k] * component_preds[k][0] for k in active_weights)
        raw_ret = sum(active_weights[k] * component_preds[k][1] for k in active_weights)

        # Incorporate bounded sentiment overlay (max 10% weight)
        blended_prob = 0.92 * raw_prob + 0.08 * sentiment_adj

        if self.calibrator is not None:
            cal_prob = float(self.calibrator.predict_proba(np.array([[blended_prob]]))[:, 1][0])
            # Shrink extreme calibration outputs toward blended_prob for stability
            prob_up = float(np.clip(0.6 * cal_prob + 0.4 * blended_prob, 0.05, 0.95))
        else:
            prob_up = float(np.clip(blended_prob, 0.05, 0.95))

        # Model disagreement across active models
        probs_list = [component_preds[k][0] for k in active_weights]
        prob_std = float(np.std(probs_list)) if len(probs_list) > 1 else 0.0
        # 1.0 = full agreement, 0.0 = maximum disagreement
        agreement = float(np.clip(1.0 - (prob_std / 0.25), 0.0, 1.0))

        # Expected return interval using validation residual + current ATR
        band = max(self.residual_std, atr_pct * 0.85, 0.005)
        exp_mid = float(raw_ret)
        exp_low = exp_mid - 1.28 * band
        exp_high = exp_mid + 1.28 * band

        if prob_up >= 0.54:
            direction = "UP"
        elif prob_up <= 0.46:
            direction = "DOWN"
        else:
            direction = "NEUTRAL"

        # Detect low-confidence predictions
        edge = abs(prob_up - 0.5)
        if agreement < 0.45 or edge < 0.04:
            conf_flag = "LOW_CONFIDENCE"
        elif agreement >= 0.72 and edge >= 0.10:
            conf_flag = "HIGH"
        else:
            conf_flag = "MODERATE"

        comp_dict = {
            k: {
                "prob_up": round(float(v[0]), 4),
                "expected_return": round(float(v[1]), 6),
                "weight": round(float(active_weights.get(k, 0.0)), 4),
            }
            for k, v in component_preds.items()
        }

        return EnsembleOutput(
            prob_up=round(prob_up, 4),
            expected_return_low=round(exp_low, 5),
            expected_return_mid=round(exp_mid, 5),
            expected_return_high=round(exp_high, 5),
            predicted_direction=direction,
            model_agreement=round(agreement, 4),
            confidence_flag=conf_flag,
            component_outputs=comp_dict,
            weights_used={k: round(float(v), 4) for k, v in active_weights.items()},
        )

    def save(self, path: str) -> None:
        joblib.dump(
            {
                "weights": self.weights,
                "retained_models": self.retained_models,
                "calibrator": self.calibrator,
                "residual_std": self.residual_std,
            },
            path,
        )

    @classmethod
    def load(cls, path: str) -> "CalibratedEnsemble":
        data = joblib.load(path)
        obj = cls()
        obj.weights = data["weights"]
        obj.retained_models = data["retained_models"]
        obj.calibrator = data["calibrator"]
        obj.residual_std = data["residual_std"]
        obj.is_fitted = True
        return obj
