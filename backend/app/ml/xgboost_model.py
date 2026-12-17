"""Model A: XGBoost + LightGBM Ensemble Tabular Predictor."""

from typing import Dict, List, Tuple
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, GradientBoostingRegressor

try:
    import xgboost as xgb
except ImportError:  # pragma: no cover - slim serverless fallback
    xgb = None  # type: ignore

try:
    import lightgbm as lgb
except ImportError:  # pragma: no cover - slim serverless fallback
    lgb = None  # type: ignore

from app.indicators.features import FEATURE_COLUMNS


class GradientBoostingPredictor:
    """Combines XGBoost and LightGBM on strictly causal technical/volatility features."""

    def __init__(self, feature_cols: List[str] | None = None, random_state: int = 42) -> None:
        self.feature_cols = feature_cols or FEATURE_COLUMNS
        self.random_state = random_state

        if xgb is not None:
            self.xgb_clf = xgb.XGBClassifier(
                n_estimators=180,
                max_depth=4,
                learning_rate=0.04,
                subsample=0.8,
                colsample_bytree=0.8,
                reg_lambda=2.0,
                min_child_weight=5,
                eval_metric="logloss",
                random_state=random_state,
                n_jobs=1,
            )
            self.xgb_reg = xgb.XGBRegressor(
                n_estimators=160,
                max_depth=4,
                learning_rate=0.04,
                subsample=0.8,
                colsample_bytree=0.8,
                reg_lambda=2.0,
                random_state=random_state,
                n_jobs=1,
            )
        else:  # pragma: no cover
            self.xgb_clf = GradientBoostingClassifier(
                n_estimators=120,
                max_depth=3,
                learning_rate=0.04,
                subsample=0.8,
                random_state=random_state,
            )
            self.xgb_reg = GradientBoostingRegressor(
                n_estimators=120,
                max_depth=3,
                learning_rate=0.04,
                subsample=0.8,
                random_state=random_state,
            )

        if lgb is not None:
            self.lgb_clf = lgb.LGBMClassifier(
                n_estimators=160,
                max_depth=4,
                learning_rate=0.04,
                subsample=0.8,
                colsample_bytree=0.8,
                reg_lambda=2.0,
                min_child_samples=15,
                random_state=random_state,
                verbose=-1,
                n_jobs=1,
            )
        else:  # pragma: no cover
            self.lgb_clf = GradientBoostingClassifier(
                n_estimators=120,
                max_depth=3,
                learning_rate=0.04,
                subsample=0.8,
                random_state=random_state,
            )
        self.is_fitted = False

    def fit(
        self,
        X_train: pd.DataFrame,
        y_dir_train: pd.Series,
        y_ret_train: pd.Series,
        X_val: pd.DataFrame | None = None,
        y_dir_val: pd.Series | None = None,
    ) -> None:
        X_tr = X_train[self.feature_cols].values
        self.xgb_clf.fit(X_tr, y_dir_train.values)
        self.xgb_reg.fit(X_tr, y_ret_train.values)
        self.lgb_clf.fit(X_tr, y_dir_train.values)
        self.is_fitted = True

    def predict(self, X: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray]:
        if not self.is_fitted:
            raise RuntimeError("GradientBoostingPredictor is not fitted.")
        Xv = X[self.feature_cols].values
        p_xgb = self.xgb_clf.predict_proba(Xv)[:, 1]
        p_lgb = self.lgb_clf.predict_proba(Xv)[:, 1]
        prob_up = 0.55 * p_xgb + 0.45 * p_lgb
        exp_ret = self.xgb_reg.predict(Xv)
        return np.clip(prob_up, 0.01, 0.99), np.clip(exp_ret, -0.25, 0.25)

    def top_feature_contributions(self, X_row: pd.DataFrame, top_k: int = 5) -> List[Dict[str, float | str]]:
        if not self.is_fitted:
            return []
        importances = self.xgb_clf.feature_importances_
        vals = X_row[self.feature_cols].iloc[-1].values
        ranked = sorted(
            zip(self.feature_cols, importances, vals),
            key=lambda item: float(item[1]),
            reverse=True,
        )[:top_k]
        return [
            {"feature": name, "importance": round(float(imp), 4), "value": round(float(val), 4)}
            for name, imp, val in ranked
        ]

    def save(self, path: str) -> None:
        joblib.dump(
            {
                "feature_cols": self.feature_cols,
                "xgb_clf": self.xgb_clf,
                "xgb_reg": self.xgb_reg,
                "lgb_clf": self.lgb_clf,
            },
            path,
        )

    @classmethod
    def load(cls, path: str) -> "GradientBoostingPredictor":
        data = joblib.load(path)
        obj = cls(feature_cols=data["feature_cols"])
        obj.xgb_clf = data["xgb_clf"]
        obj.xgb_reg = data["xgb_reg"]
        obj.lgb_clf = data["lgb_clf"]
        obj.is_fitted = True
        return obj
