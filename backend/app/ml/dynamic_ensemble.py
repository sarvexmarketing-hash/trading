"""Module 7: Dynamic Regime-Aware Ensemble Engine with Model Disabling & NO_TRADE Gate."""

from dataclasses import dataclass
from typing import Dict, List, Tuple

import numpy as np
from sklearn.linear_model import LogisticRegression

from app.ml.evaluation import evaluate_predictions


@dataclass
class DynamicEnsembleDecision:
    decision: str          # LONG | SHORT | NO_TRADE
    prob_up: float
    expected_return_mid: float
    model_agreement: float
    regime_used: str
    active_weights: Dict[str, float]
    disabled_models: List[str]
    no_trade_reason: str | None
    ece_validation: float


class DynamicRegimeEnsemble:
    """Evaluates models per (regime, horizon), disables failing models, and gates NO_TRADE."""

    def __init__(self, min_val_acc: float = 0.48, max_brier_excess: float = 0.015) -> None:
        self.min_val_acc = min_val_acc
        self.max_brier_excess = max_brier_excess
        self.regime_weights: Dict[str, Dict[str, float]] = {}
        self.disabled_by_regime: Dict[str, List[str]] = {}
        self.global_weights: Dict[str, float] = {}
        self.global_disabled: List[str] = []
        self.calibrator: LogisticRegression | None = None
        self.val_ece: float = 0.1
        self.is_fitted = False

    def _compute_weights_for_mask(
        self,
        val_preds: Dict[str, Tuple[np.ndarray, np.ndarray]],
        base_prob: np.ndarray,
        base_ret: np.ndarray,
        y_dir: np.ndarray,
        y_ret: np.ndarray,
        mask: np.ndarray,
    ) -> Tuple[Dict[str, float], List[str]]:
        if int(np.sum(mask)) < 15:
            return {}, []

        yd_m = y_dir[mask]
        yr_m = y_ret[mask]
        bp_m = base_prob[mask]
        br_m = base_ret[mask]
        base_m = evaluate_predictions(yd_m, yr_m, bp_m, br_m)
        base_brier = float(base_m["brier_score"])

        scores: Dict[str, float] = {}
        disabled: List[str] = []

        for name, (probs, rets) in val_preds.items():
            m = evaluate_predictions(yd_m, yr_m, probs[mask], rets[mask])
            acc = float(m["directional_accuracy"])
            brier = float(m["brier_score"])
            ece = float(m["ece"])
            brier_skill = base_brier - brier

            # Disable models failing minimum validation performance or severe miscalibration
            if acc < self.min_val_acc or brier > (base_brier + self.max_brier_excess) or ece > 0.25:
                disabled.append(name)
                continue

            skill = max(0.05, (acc - 0.45) * 2.5 + max(0.0, brier_skill) * 4.0)
            scores[name] = skill

        if not scores:
            return {}, disabled

        total = sum(scores.values())
        return {k: round(v / total, 4) for k, v in scores.items()}, disabled

    def fit(
        self,
        val_preds: Dict[str, Tuple[np.ndarray, np.ndarray]],
        base_prob: np.ndarray,
        base_ret: np.ndarray,
        y_dir_val: np.ndarray,
        y_ret_val: np.ndarray,
        val_regimes: List[str],
    ) -> Dict[str, object]:
        all_mask = np.ones(len(y_dir_val), dtype=bool)
        self.global_weights, self.global_disabled = self._compute_weights_for_mask(
            val_preds, base_prob, base_ret, y_dir_val, y_ret_val, all_mask
        )

        reg_arr = np.array(val_regimes)
        for reg in sorted(set(val_regimes)):
            mask = reg_arr == reg
            w, dis = self._compute_weights_for_mask(val_preds, base_prob, base_ret, y_dir_val, y_ret_val, mask)
            self.regime_weights[reg] = w
            self.disabled_by_regime[reg] = dis

        # Fit single validation probability calibrator on active global weights (or uniform if all disabled)
        use_w = self.global_weights if self.global_weights else {k: 1.0 / len(val_preds) for k in val_preds}
        ens_p = np.zeros(len(y_dir_val), dtype=float)
        ens_r = np.zeros(len(y_dir_val), dtype=float)
        for k, w in use_w.items():
            ens_p += w * val_preds[k][0]
            ens_r += w * val_preds[k][1]

        if len(np.unique(y_dir_val)) > 1 and len(y_dir_val) >= 25:
            lr = LogisticRegression(C=1.0)
            lr.fit(ens_p.reshape(-1, 1), y_dir_val.astype(int))
            self.calibrator = lr
            cal_p = lr.predict_proba(ens_p.reshape(-1, 1))[:, 1]
            self.val_ece = float(evaluate_predictions(y_dir_val, y_ret_val, cal_p, ens_r)["ece"])
        else:
            self.calibrator = None
            self.val_ece = float(evaluate_predictions(y_dir_val, y_ret_val, ens_p, ens_r)["ece"])

        self.is_fitted = True
        return {
            "global_weights": self.global_weights,
            "global_disabled": self.global_disabled,
            "regime_weights": self.regime_weights,
            "disabled_by_regime": self.disabled_by_regime,
            "validation_ece": round(self.val_ece, 4),
        }

    def predict(
        self,
        component_preds: Dict[str, Tuple[float, float]],
        regime: str,
        estimated_cost_pct: float = 0.0025,
    ) -> DynamicEnsembleDecision:
        if not self.is_fitted:
            raise RuntimeError("DynamicRegimeEnsemble must be fitted first.")

        weights = self.regime_weights.get(regime) or self.global_weights
        disabled = self.disabled_by_regime.get(regime, self.global_disabled)

        if not weights:
            return DynamicEnsembleDecision(
                decision="NO_TRADE",
                prob_up=0.5,
                expected_return_mid=0.0,
                model_agreement=0.0,
                regime_used=regime,
                active_weights={},
                disabled_models=list(component_preds.keys()),
                no_trade_reason=f"All models failed minimum validation floor in regime '{regime}'.",
                ece_validation=round(self.val_ece, 4),
            )

        active = {k: w for k, w in weights.items() if k in component_preds}
        if not active:
            return DynamicEnsembleDecision(
                decision="NO_TRADE",
                prob_up=0.5,
                expected_return_mid=0.0,
                model_agreement=0.0,
                regime_used=regime,
                active_weights={},
                disabled_models=disabled,
                no_trade_reason="No active model outputs available.",
                ece_validation=round(self.val_ece, 4),
            )
        s = sum(active.values())
        active = {k: round(v / s, 4) for k, v in active.items()}

        raw_prob = sum(active[k] * component_preds[k][0] for k in active)
        exp_ret = sum(active[k] * component_preds[k][1] for k in active)

        if self.calibrator is not None:
            cal_p = float(self.calibrator.predict_proba(np.array([[raw_prob]]))[:, 1][0])
            prob_up = float(np.clip(0.65 * cal_p + 0.35 * raw_prob, 0.05, 0.95))
        else:
            prob_up = float(np.clip(raw_prob, 0.05, 0.95))

        probs = [component_preds[k][0] for k in active]
        prob_std = float(np.std(probs)) if len(probs) > 1 else 0.0
        agreement = float(np.clip(1.0 - (prob_std / 0.25), 0.0, 1.0))

        edge = abs(prob_up - 0.5)
        no_trade_reason = None
        if agreement < 0.50:
            decision = "NO_TRADE"
            no_trade_reason = f"High model disagreement (agreement={agreement:.0%} < 50%)."
        elif edge < 0.035:
            decision = "NO_TRADE"
            no_trade_reason = f"Insufficient calibrated directional edge (P(up)={prob_up:.1%})."
        elif abs(exp_ret) <= estimated_cost_pct:
            decision = "NO_TRADE"
            no_trade_reason = f"Expected return ({exp_ret*100:.2f}%) does not clear round-trip cost ({estimated_cost_pct*100:.2f}%)."
        else:
            decision = "LONG" if prob_up > 0.5 else "SHORT"

        return DynamicEnsembleDecision(
            decision=decision,
            prob_up=round(prob_up, 4),
            expected_return_mid=round(float(exp_ret), 5),
            model_agreement=round(agreement, 4),
            regime_used=regime,
            active_weights=active,
            disabled_models=disabled,
            no_trade_reason=no_trade_reason,
            ece_validation=round(self.val_ece, 4),
        )
