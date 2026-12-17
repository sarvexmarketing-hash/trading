"""Prediction Maturity Evaluator & Historical Accuracy Dashboard Aggregator.

Strictly never includes predictions whose evaluation horizon has not matured.
"""

from datetime import datetime
from typing import Dict, List

import numpy as np
from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session

from app.db.models import HistoricalCandle, MLModel, ModelVersion, Prediction, Stock
from app.market_data.calendar import UTC


def evaluate_matured_predictions(db: Session, as_of: datetime | None = None) -> Dict[str, int]:
    """Compare matured predictions (target_timestamp <= as_of) against realized candle prices."""
    now = as_of or datetime.now(UTC)
    pending = db.execute(
        select(Prediction).where(
            Prediction.is_matured == False,  # noqa: E712
            Prediction.target_timestamp <= now,
        )
    ).scalars().all()

    evaluated = 0
    for pred in pending:
        tf = "15m" if pred.horizon == "15m" else ("1h" if pred.horizon == "1h" else "1d")
        realized = db.execute(
            select(HistoricalCandle)
            .where(
                HistoricalCandle.stock_id == pred.stock_id,
                HistoricalCandle.timeframe == tf,
                HistoricalCandle.timestamp >= pred.target_timestamp,
            )
            .order_by(asc(HistoricalCandle.timestamp))
            .limit(1)
        ).scalar_one_or_none()

        if realized is None and tf != "1d":
            realized = db.execute(
                select(HistoricalCandle)
                .where(
                    HistoricalCandle.stock_id == pred.stock_id,
                    HistoricalCandle.timeframe == "1d",
                    HistoricalCandle.timestamp >= pred.target_timestamp,
                )
                .order_by(asc(HistoricalCandle.timestamp))
                .limit(1)
            ).scalar_one_or_none()

        if realized is None:
            continue

        actual_price = float(realized.close)
        actual_ret = (actual_price - pred.reference_price) / pred.reference_price if pred.reference_price else 0.0
        actual_dir = "UP" if actual_ret > 0 else ("DOWN" if actual_ret < 0 else "NEUTRAL")

        pred.actual_price = round(actual_price, 2)
        pred.actual_return = round(actual_ret, 6)
        pred.was_direction_correct = (pred.predicted_direction == actual_dir) if pred.predicted_direction != "NEUTRAL" else None
        pred.is_matured = True
        pred.evaluated_at = now
        evaluated += 1

    if evaluated > 0:
        db.commit()
    return {"checked": len(pending), "matured_and_evaluated": evaluated}


def build_accuracy_dashboard(db: Session) -> Dict[str, object]:
    """Compute Historical Accuracy Dashboard strictly from matured predictions."""
    evaluate_matured_predictions(db)

    rows = db.execute(
        select(Prediction, Stock)
        .join(Stock, Prediction.stock_id == Stock.id)
        .order_by(desc(Prediction.prediction_timestamp))
        .limit(300)
    ).all()

    matured = [(p, s) for p, s in rows if p.is_matured and p.actual_return is not None]
    pending = [(p, s) for p, s in rows if not p.is_matured]

    # Bullish & Bearish directional accuracy (strictly matured)
    bull_preds = [p for p, _ in matured if p.predicted_direction == "UP" and p.was_direction_correct is not None]
    bear_preds = [p for p, _ in matured if p.predicted_direction == "DOWN" and p.was_direction_correct is not None]
    dir_preds = [p for p, _ in matured if p.was_direction_correct is not None]

    overall_acc = round(sum(1 for p in dir_preds if p.was_direction_correct) / len(dir_preds) * 100.0, 2) if dir_preds else None
    bull_acc = round(sum(1 for p in bull_preds if p.was_direction_correct) / len(bull_preds) * 100.0, 2) if bull_preds else None
    bear_acc = round(sum(1 for p in bear_preds if p.was_direction_correct) / len(bear_preds) * 100.0, 2) if bear_preds else None

    # Prediction errors (MAE & RMSE on expected_return_mid vs actual_return)
    if matured:
        errs = np.array([abs(float(p.expected_return_mid) - float(p.actual_return)) for p, _ in matured])
        sq_errs = errs ** 2
        mae_pct = round(float(np.mean(errs)) * 100.0, 3)
        rmse_pct = round(float(np.sqrt(np.mean(sq_errs))) * 100.0, 3)
    else:
        mae_pct = None
        rmse_pct = None

    # Confidence Calibration (predicted prob_up buckets vs actual UP rate, matured only)
    cal_buckets = [(0.0, 0.4, "0-40%"), (0.4, 0.5, "40-50%"), (0.5, 0.6, "50-60%"), (0.6, 1.01, "60-100%")]
    calibration: List[dict] = []
    for lo, hi, label in cal_buckets:
        in_b = [p for p, _ in matured if lo <= p.prob_up < hi]
        if in_b:
            actual_up = sum(1 for p in in_b if float(p.actual_return) > 0) / len(in_b)
            avg_prob = sum(p.prob_up for p in in_b) / len(in_b)
            calibration.append(
                {
                    "bucket": label,
                    "count": len(in_b),
                    "avg_predicted_prob_pct": round(avg_prob * 100.0, 1),
                    "actual_up_rate_pct": round(actual_up * 100.0, 1),
                }
            )

    # Performance by Market Regime (matured only)
    regime_stats: Dict[str, List[bool]] = {}
    for p, _ in matured:
        if p.was_direction_correct is None:
            continue
        reg = (p.component_outputs or {}).get("regime", "UNKNOWN")
        regime_stats.setdefault(str(reg), []).append(bool(p.was_direction_correct))

    by_regime = [
        {
            "regime": reg,
            "matured_count": len(outcomes),
            "accuracy_pct": round(sum(1 for o in outcomes if o) / len(outcomes) * 100.0, 2),
        }
        for reg, outcomes in regime_stats.items()
    ]

    # Model Comparison from latest registered versions
    versions = db.execute(
        select(ModelVersion, MLModel)
        .join(MLModel, ModelVersion.model_id == MLModel.id)
        .order_by(desc(ModelVersion.trained_at))
        .limit(40)
    ).all()
    model_comparison = []
    seen = set()
    for mv, m in versions:
        key = (m.name, mv.horizon)
        if key in seen:
            continue
        seen.add(key)
        model_comparison.append(
            {
                "model_name": m.name,
                "family": m.family,
                "version": mv.version,
                "horizon": mv.horizon,
                "oos_metrics": mv.oos_metrics,
                "beats_baseline": mv.beats_baseline,
                "trained_at": mv.trained_at.isoformat(),
            }
        )

    history = [
        {
            "id": str(p.id),
            "symbol": s.symbol,
            "horizon": p.horizon,
            "prediction_timestamp": p.prediction_timestamp.isoformat(),
            "target_timestamp": p.target_timestamp.isoformat(),
            "reference_price": p.reference_price,
            "predicted_direction": p.predicted_direction,
            "prob_up": p.prob_up,
            "expected_return_mid_pct": round(p.expected_return_mid * 100.0, 2),
            "regime": (p.component_outputs or {}).get("regime", "UNKNOWN"),
            "data_freshness": p.data_freshness,
            "is_matured": p.is_matured,
            "actual_price": p.actual_price,
            "actual_return_pct": round(p.actual_return * 100.0, 2) if p.actual_return is not None else None,
            "was_direction_correct": p.was_direction_correct,
        }
        for p, s in rows[:60]
    ]

    return {
        "summary": {
            "matured_count": len(matured),
            "pending_excluded_count": len(pending),
            "overall_accuracy_pct": overall_acc,
            "bullish_count": len(bull_preds),
            "bullish_success_rate_pct": bull_acc,
            "bearish_count": len(bear_preds),
            "bearish_success_rate_pct": bear_acc,
            "mae_pct": mae_pct,
            "rmse_pct": rmse_pct,
        },
        "confidence_calibration": calibration,
        "performance_by_regime": by_regime,
        "model_comparison": model_comparison,
        "prediction_history": history,
    }
