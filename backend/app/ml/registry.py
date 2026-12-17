"""Model Registry & Live/On-Demand Inference Engine."""

from datetime import datetime, timedelta
import json
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import MLModel, ModelVersion, NewsArticle, Prediction, SentimentScore, Stock
from app.indicators.engine import compute_indicators, summarize_latest_indicators
from app.indicators.features import build_feature_matrix
from app.market_data.base import DataFreshness
from app.market_data.calendar import UTC
from app.ml.baselines import StatisticalBaselines
from app.ml.ensemble import CalibratedEnsemble
from app.ml.lstm_model import LSTMSequencePredictor
from app.ml.sentiment_model import FinancialSentimentAnalyzer, SentimentResult
from app.ml.trainer import train_models_for_horizon
from app.ml.transformer_model import TransformerPredictor
from app.ml.xgboost_model import GradientBoostingPredictor

HORIZON_TIMEDELTA: Dict[str, timedelta] = {
    "15m": timedelta(minutes=15),
    "1h": timedelta(hours=1),
    "1d": timedelta(days=1),
    "5d": timedelta(days=5),
    "10d": timedelta(days=10),
}


def load_artifacts_or_train(
    ohlcv_df: pd.DataFrame,
    symbol: str,
    horizon: str = "1d",
    db: Session | None = None,
) -> dict:
    settings = get_settings()
    base_dir = Path(settings.MODEL_ARTIFACT_DIR) / symbol.upper() / horizon
    meta_file = base_dir / "metadata.json"

    if not meta_file.exists():
        train_models_for_horizon(ohlcv_df, symbol=symbol, horizon=horizon, db=db)

    meta = json.loads(meta_file.read_text())
    return {
        "metadata": meta,
        "xgb": GradientBoostingPredictor.load(str(base_dir / "xgboost.joblib")),
        "lstm": LSTMSequencePredictor.load(str(base_dir / "lstm.pt")),
        "transformer": TransformerPredictor.load(str(base_dir / "transformer.pt")),
        "ensemble": CalibratedEnsemble.load(str(base_dir / "ensemble.joblib")),
    }


def run_prediction_inference(
    db: Session,
    stock: Stock,
    ohlcv_df: pd.DataFrame,
    horizon: str = "1d",
    data_freshness: DataFreshness = DataFreshness.DEMO,
    persist: bool = True,
) -> Dict[str, object]:
    """Generate an explainable multi-model prediction for a stock & horizon."""
    # Ensure sufficient history; if horizon is intraday and df is daily, we still run cleanly on available bars
    artifacts = load_artifacts_or_train(ohlcv_df, symbol=stock.symbol, horizon=horizon, db=db)

    X_feat, _, _ = build_feature_matrix(ohlcv_df, horizon_bars=1, include_targets=False)
    if X_feat.empty:
        raise ValueError(f"Insufficient valid feature rows for {stock.symbol}")

    ind_df = compute_indicators(ohlcv_df)
    ind_summary = summarize_latest_indicators(ind_df)

    # Latest window for sequence models
    tail_feat = X_feat.tail(30)
    p_xgb, r_xgb = artifacts["xgb"].predict(tail_feat.tail(1))
    p_lstm, r_lstm = artifacts["lstm"].predict(tail_feat)
    p_tf, r_tf, regimes = artifacts["transformer"].predict_with_regime(tail_feat)

    # Statistical ARIMA & Historical Baseline
    baseline = StatisticalBaselines()
    baseline.hist_mean_ret = float(artifacts["metadata"].get("baseline_hist_mean_ret", 0.0))
    baseline.hist_pos_rate = float(artifacts["metadata"].get("baseline_hist_pos_rate", 0.5))
    arima_fc = baseline.predict_arima(ohlcv_df["close"])

    # Sentiment Model D (from DB news articles for this stock)
    sentiment_adj = 0.5
    sentiment_summary = {"net_sentiment": 0.0, "impact_weighted_sentiment": 0.0, "article_count": 0}
    recent_scores = db.execute(
        select(SentimentScore)
        .join(NewsArticle, SentimentScore.article_id == NewsArticle.id)
        .where(SentimentScore.stock_id == stock.id)
        .order_by(desc(NewsArticle.published_at))
        .limit(10)
    ).scalars().all()
    if recent_scores:
        analyzer = FinancialSentimentAnalyzer()
        results = [
            SentimentResult(
                label=s.label,
                positive_prob=s.positive_prob,
                negative_prob=s.negative_prob,
                neutral_prob=s.neutral_prob,
                net_score=s.net_score,
                impact_score=s.impact_score,
                model_name=s.model_name,
            )
            for s in recent_scores
        ]
        agg = analyzer.aggregate_stock_sentiment(results)
        sentiment_adj = agg["prob_up_adj"]
        sentiment_summary = {
            "net_sentiment": agg["net_sentiment"],
            "impact_weighted_sentiment": agg["impact_weighted_sentiment"],
            "article_count": len(results),
        }

    latest_atr_pct = float(tail_feat.iloc[-1]["atr_pct"])
    comp_preds = {
        "xgboost": (float(p_xgb[-1]), float(r_xgb[-1])),
        "lstm": (float(p_lstm[-1]), float(r_lstm[-1])),
        "transformer": (float(p_tf[-1]), float(r_tf[-1])),
        "baseline": (float(arima_fc.prob_up), float(arima_fc.expected_return)),
    }

    ens_out = artifacts["ensemble"].predict_single(
        comp_preds,
        sentiment_adj=sentiment_adj,
        atr_pct=latest_atr_pct,
    )

    # Mark LOW_CONFIDENCE if data is STALE or UNAVAILABLE
    confidence_flag = ens_out.confidence_flag
    if data_freshness in (DataFreshness.STALE, DataFreshness.UNAVAILABLE):
        confidence_flag = "LOW_CONFIDENCE"

    last_ts = pd.to_datetime(ohlcv_df["timestamp"].iloc[-1]).to_pydatetime()
    if last_ts.tzinfo is None:
        last_ts = last_ts.replace(tzinfo=UTC)
    ref_price = float(ohlcv_df["close"].iloc[-1])
    target_ts = last_ts + HORIZON_TIMEDELTA.get(horizon, timedelta(days=1))

    top_feats = artifacts["xgb"].top_feature_contributions(tail_feat.tail(1), top_k=5)
    regime = regimes[-1]
    explanation = _build_explanation(
        symbol=stock.symbol,
        horizon=horizon,
        ens_out=ens_out,
        regime=regime,
        ind_summary=ind_summary,
        sentiment_summary=sentiment_summary,
        top_feats=top_feats,
        data_freshness=data_freshness,
    )

    # Attach ensemble ModelVersion id if registered
    ens_mv_id = None
    ens_mv = db.execute(
        select(ModelVersion)
        .join(MLModel, ModelVersion.model_id == MLModel.id)
        .where(MLModel.name == "calibrated_ensemble", ModelVersion.horizon == horizon)
        .order_by(desc(ModelVersion.trained_at))
        .limit(1)
    ).scalar_one_or_none()
    if ens_mv:
        ens_mv_id = ens_mv.id

    component_payload = {
        **ens_out.component_outputs,
        "sentiment": {
            "prob_up_adj": sentiment_adj,
            **sentiment_summary,
        },
        "regime": regime,
        "top_features": top_feats,
    }

    pred_id: Optional[str] = None
    if persist:
        pred_row = Prediction(
            stock_id=stock.id,
            model_version_id=ens_mv_id,
            horizon=horizon,
            prediction_timestamp=last_ts,
            target_timestamp=target_ts,
            reference_price=round(ref_price, 2),
            predicted_direction=ens_out.predicted_direction,
            prob_up=ens_out.prob_up,
            expected_return_low=ens_out.expected_return_low,
            expected_return_mid=ens_out.expected_return_mid,
            expected_return_high=ens_out.expected_return_high,
            model_agreement=ens_out.model_agreement,
            confidence_flag=confidence_flag,
            data_freshness=data_freshness.value,
            component_outputs=component_payload,
            explanation=explanation,
        )
        db.add(pred_row)
        db.commit()
        db.refresh(pred_row)
        pred_id = str(pred_row.id)

    result_payload = {
        "prediction_id": pred_id,
        "symbol": stock.symbol,
        "horizon": horizon,
        "prediction_timestamp": last_ts.isoformat(),
        "target_timestamp": target_ts.isoformat(),
        "reference_price": round(ref_price, 2),
        "predicted_direction": ens_out.predicted_direction,
        "prob_up": ens_out.prob_up,
        "prob_down": round(1.0 - ens_out.prob_up, 4),
        "expected_return_low_pct": round(ens_out.expected_return_low * 100, 2),
        "expected_return_mid_pct": round(ens_out.expected_return_mid * 100, 2),
        "expected_return_high_pct": round(ens_out.expected_return_high * 100, 2),
        "forecast_price_low": round(ref_price * (1.0 + ens_out.expected_return_low), 2),
        "forecast_price_mid": round(ref_price * (1.0 + ens_out.expected_return_mid), 2),
        "forecast_price_high": round(ref_price * (1.0 + ens_out.expected_return_high), 2),
        "model_agreement": ens_out.model_agreement,
        "confidence_flag": confidence_flag,
        "regime": regime,
        "data_source": str(ohlcv_df["data_source"].iloc[-1]) if "data_source" in ohlcv_df.columns else "market_db",
        "data_freshness": data_freshness.value,
        "component_outputs": component_payload,
        "indicators": ind_summary,
        "explanation": explanation,
        "model_metadata": {
            "version": artifacts["metadata"]["version"],
            "oos_ensemble_metrics": artifacts["metadata"]["oos_metrics"]["ensemble"],
        },
    }
    if persist:
        from app.ml.ledger import record_ledger_entry

        record_ledger_entry(
            db=db,
            stock=stock,
            prediction_payload=result_payload,
            model_version=str(artifacts["metadata"]["version"]),
            commit=True,
        )
    return result_payload


def _build_explanation(
    symbol: str,
    horizon: str,
    ens_out,
    regime: str,
    ind_summary: dict,
    sentiment_summary: dict,
    top_feats: List[dict],
    data_freshness: DataFreshness,
) -> str:
    rsi = ind_summary.get("momentum", {}).get("rsi_14")
    trend_bias = ind_summary.get("trend", {}).get("bias", "NEUTRAL")
    feat_str = ", ".join(f"{f['feature']}={f['value']}" for f in top_feats[:3])
    parts = [
        f"Ensemble forecasts {ens_out.predicted_direction} for {symbol} over {horizon} "
        f"(calibrated P(up)={ens_out.prob_up:.1%}, expected range {ens_out.expected_return_low*100:.2f}% to {ens_out.expected_return_high*100:.2f}%).",
        f"Regime={regime}; Trend={trend_bias}; RSI(14)={rsi}; Model agreement={ens_out.model_agreement:.0%}.",
        f"Top drivers: {feat_str}.",
    ]
    if sentiment_summary.get("article_count", 0) > 0:
        parts.append(
            f"News sentiment ({sentiment_summary['article_count']} items): net={sentiment_summary['net_sentiment']:+.2f}."
        )
    if data_freshness != DataFreshness.LIVE:
        parts.append(f"Data source status: {data_freshness.value} (probabilistic estimate, not a guaranteed outcome).")
    return " ".join(parts)
