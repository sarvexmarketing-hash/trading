"""Tests for ML Pipeline: Baselines, XGBoost, LSTM, Transformer, Ensemble, FinBERT, Drift & Maturity."""

from datetime import datetime, timedelta
import pandas as pd

from app.db.models import Prediction, Stock
from app.indicators.features import build_feature_matrix
from app.market_data.calendar import UTC
from app.market_data.providers.demo_provider import DemoMarketDataProvider
from app.ml.maturity import evaluate_matured_predictions
from app.ml.sentiment_model import FinancialSentimentAnalyzer
from app.ml.trainer import train_models_for_horizon


def test_feature_matrix_drops_unmatured_tail_rows():
    prov = DemoMarketDataProvider()
    end = datetime(2026, 12, 10, tzinfo=UTC)
    candles = prov.fetch_candles("INFY", "NSE", "1d", end - timedelta(days=400), end)
    df = pd.DataFrame([c.__dict__ for c in candles])
    X_train, y_dir, y_ret = build_feature_matrix(df, horizon_bars=5, include_targets=True)
    X_inf, _, _ = build_feature_matrix(df, horizon_bars=5, include_targets=False)
    assert len(X_inf) - len(X_train) == 5
    assert len(X_train) == len(y_dir) == len(y_ret)


def test_multi_model_training_and_oos_evaluation(db_session):
    prov = DemoMarketDataProvider()
    end = datetime(2026, 12, 10, tzinfo=UTC)
    candles = prov.fetch_candles("RELIANCE", "NSE", "1d", end - timedelta(days=650), end)
    df = pd.DataFrame([c.__dict__ for c in candles])

    meta = train_models_for_horizon(df, symbol="RELIANCE", horizon="1d", db=db_session)
    assert "oos_metrics" in meta
    assert set(meta["oos_metrics"].keys()) == {"baseline", "xgboost", "lstm", "transformer", "ensemble"}
    assert 0.0 <= meta["oos_metrics"]["ensemble"]["directional_accuracy"] <= 1.0
    assert meta["drift_metrics"]["rsi_psi"] >= 0.0


def test_finbert_lexicon_sentiment():
    analyzer = FinancialSentimentAnalyzer()
    pos = analyzer.score_text("Reliance posts record quarterly profit growth and margin expansion beat")
    neg = analyzer.score_text("Company faces fraud investigation, earnings miss, and rating downgrade")
    assert pos.label == "positive"
    assert pos.net_score > 0
    assert neg.label == "negative"
    assert neg.net_score < 0


def test_immature_predictions_never_scored(db_session):
    stock = db_session.query(Stock).filter(Stock.symbol == "RELIANCE").first()
    future_ts = datetime.now(UTC) + timedelta(days=30)
    pred = Prediction(
        stock_id=stock.id,
        horizon="10d",
        prediction_timestamp=datetime.now(UTC),
        target_timestamp=future_ts,
        reference_price=1285.0,
        predicted_direction="UP",
        prob_up=0.62,
        expected_return_low=-0.01,
        expected_return_mid=0.02,
        expected_return_high=0.05,
        model_agreement=0.8,
        confidence_flag="MODERATE",
        data_freshness="DEMO",
        component_outputs={},
        explanation="Future immature prediction test",
        is_matured=False,
    )
    db_session.add(pred)
    db_session.commit()

    evaluate_matured_predictions(db_session)
    db_session.refresh(pred)
    assert pred.is_matured is False
    assert pred.was_direction_correct is None
