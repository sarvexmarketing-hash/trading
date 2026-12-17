# AI & ML Model Documentation

## Multi-Model Ensemble Architecture

| Component | Family | Purpose | Key Guardrails |
|---|---|---|---|
| **Model A** | `XGBoost + LightGBM` | Tabular direction probability & expected return regression on 29 stationary causal features | Strict chronological split, L2 regularization |
| **Model B** | `PyTorch GRU/LSTM` | 2-layer sequential neural network (`seq_len=20`) capturing short-term temporal dynamics | Standardization fit only on train fold; Huber + BCE loss |
| **Model C** | `Temporal Transformer` | Causal self-attention encoder with auxiliary market regime head (`BULL_TREND`, `SIDEWAYS_RANGE`, `BEAR_VOLATILE`) | Upper-triangular causal attention mask |
| **Model D** | `FinBERT / Lexicon` | Financial news sentiment (`ProsusAI/finbert` when enabled, or deterministic financial lexicon scorer) | Bounded max 10% overlay weight; unverified sources tagged `DEMO` |
| **Model E** | `Statistical Baselines` | Naive random-walk persistence, historical return drift, and `ARIMA(1,0,1)` | Benchmark floor: ML models must demonstrate OOS value vs baseline |

## Validation-Weighted Ensemble & Calibration

1. Chronological Split: **60% Train** / **20% Validation** / **20% Out-of-Sample Test**.
2. Each ML model is evaluated on the **Validation** fold against the statistical baseline using Brier score and directional accuracy. Models failing to match baseline skill are down-weighted or excluded.
3. A Logistic probability calibrator is fit **exclusively on the validation fold** (never on the test fold).
4. Model disagreement is measured via standard deviation across component `prob_up` outputs; high disagreement or near-50% calibrated probability triggers `LOW_CONFIDENCE`.

## Drift & Prediction Maturity Monitoring

- **Feature Drift**: Population Stability Index (`PSI`) compares train vs recent/test distributions for RSI, historical volatility, and 5-bar returns.
- **Matured Accuracy Only**: `evaluate_matured_predictions()` grades predictions **only after** `target_timestamp <= latest_candle.timestamp`. Pending predictions are never included in accuracy percentages.
