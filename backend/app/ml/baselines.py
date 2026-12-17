"""Model E: Statistical Baseline Models (Naive, Historical Return, ARIMA/AR)."""

from dataclasses import dataclass
from typing import Dict
import warnings

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
try:
    from statsmodels.tsa.arima.model import ARIMA
except ImportError:  # pragma: no cover - slim serverless fallback
    ARIMA = None  # type: ignore


@dataclass
class ModelForecast:
    model_name: str
    prob_up: float
    expected_return: float
    metadata: Dict[str, float | str]


class StatisticalBaselines:
    """Benchmark models used to verify that ML models add genuine out-of-sample value."""

    def __init__(self) -> None:
        self.hist_mean_ret: float = 0.0
        self.hist_pos_rate: float = 0.5
        self.ar_model = Ridge(alpha=1.0)
        self.ar_fitted = False

    def fit(self, features: pd.DataFrame, y_dir: pd.Series, y_ret: pd.Series) -> None:
        self.hist_mean_ret = float(np.clip(y_ret.mean(), -0.05, 0.05))
        self.hist_pos_rate = float(np.clip(y_dir.mean(), 0.35, 0.65))

        lag_cols = [c for c in ["ret_1", "ret_3", "ret_5", "ret_10", "ret_20"] if c in features.columns]
        if lag_cols and len(features) >= 30:
            self.ar_model.fit(features[lag_cols].values, y_ret.values)
            self.ar_fitted = True

    def predict_naive(self, features_row: pd.Series) -> ModelForecast:
        # Random-walk persistence / 0.5 prior
        last_ret = float(features_row.get("ret_1", 0.0))
        prob = 0.52 if last_ret > 0 else 0.48 if last_ret < 0 else 0.50
        return ModelForecast(
            model_name="baseline_naive",
            prob_up=prob,
            expected_return=0.0,
            metadata={"method": "random_walk_persistence"},
        )

    def predict_historical_return(self) -> ModelForecast:
        return ModelForecast(
            model_name="baseline_historical_return",
            prob_up=self.hist_pos_rate,
            expected_return=self.hist_mean_ret,
            metadata={"hist_mean_ret": round(self.hist_mean_ret, 6)},
        )

    def predict_arima(self, recent_closes: pd.Series) -> ModelForecast:
        """Fit lightweight ARIMA(1,0,1) on recent log returns; falls back to Ridge AR."""
        if ARIMA is not None and len(recent_closes) >= 40:
            log_rets = np.diff(np.log(np.clip(recent_closes.tail(120).values, 1e-6, None)))
            if np.std(log_rets) > 1e-8:
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")
                        model = ARIMA(log_rets, order=(1, 0, 1))
                        res = model.fit()
                        fc = float(np.clip(res.forecast(steps=1)[0], -0.05, 0.05))
                        sigma = float(np.std(log_rets)) + 1e-6
                        z = fc / sigma
                        prob = float(1.0 / (1.0 + np.exp(-1.5 * z)))
                        return ModelForecast(
                            model_name="baseline_arima",
                            prob_up=float(np.clip(prob, 0.05, 0.95)),
                            expected_return=fc,
                            metadata={"order": "ARIMA(1,0,1)"},
                        )
                except Exception:
                    pass

        return ModelForecast(
            model_name="baseline_arima",
            prob_up=self.hist_pos_rate,
            expected_return=self.hist_mean_ret,
            metadata={"order": "fallback_drift"},
        )

    def predict_batch_historical(self, n: int) -> tuple[np.ndarray, np.ndarray]:
        probs = np.full(n, self.hist_pos_rate, dtype=float)
        rets = np.full(n, self.hist_mean_ret, dtype=float)
        return probs, rets
