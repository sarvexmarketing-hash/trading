"""AI Model Performance Center & Drift Monitoring Endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.v1.helpers import load_candles_df, resolve_stock
from app.db.models import MLModel, ModelVersion, Prediction, Stock
from app.db.session import get_db
from app.ml.ledger import compute_ledger_analytics
from app.ml.maturity import build_accuracy_dashboard, evaluate_matured_predictions
from app.ml.walk_forward import run_walk_forward_validation

router = APIRouter(prefix="/models", tags=["Model Performance"])


class WalkForwardRequest(BaseModel):
    symbol: str = "RELIANCE"
    exchange: str = "NSE"
    timeframe: str = "1d"
    horizon: str = "1d"
    n_folds: int = 3


@router.get("/performance")
def get_model_performance(db: Session = Depends(get_db)):
    evaluate_matured_predictions(db)

    versions = db.execute(
        select(ModelVersion, MLModel)
        .join(MLModel, ModelVersion.model_id == MLModel.id)
        .order_by(desc(ModelVersion.trained_at))
        .limit(40)
    ).all()

    model_rows = []
    seen_model_horizon = set()
    for mv, m in versions:
        key = (m.name, mv.horizon)
        if key in seen_model_horizon:
            continue
        seen_model_horizon.add(key)
        model_rows.append(
            {
                "model_name": m.name,
                "family": m.family,
                "version": mv.version,
                "horizon": mv.horizon,
                "trained_at": mv.trained_at.isoformat(),
                "last_evaluated_at": mv.last_evaluated_at.isoformat() if mv.last_evaluated_at else None,
                "validation_metrics": mv.validation_metrics,
                "oos_metrics": mv.oos_metrics,
                "drift_metrics": mv.drift_metrics,
                "beats_baseline": mv.beats_baseline,
                "status": mv.status,
            }
        )

    # Prediction tracking: separate matured vs pending (never score accuracy on immature predictions)
    all_preds = db.execute(
        select(Prediction, Stock)
        .join(Stock, Prediction.stock_id == Stock.id)
        .order_by(desc(Prediction.prediction_timestamp))
        .limit(50)
    ).all()

    matured_preds = [p for p, _ in all_preds if p.is_matured and p.was_direction_correct is not None]
    matured_acc = (
        round(sum(1 for p in matured_preds if p.was_direction_correct) / len(matured_preds) * 100.0, 2)
        if matured_preds
        else None
    )

    recent_outcomes = [
        {
            "id": str(p.id),
            "symbol": s.symbol,
            "horizon": p.horizon,
            "prediction_timestamp": p.prediction_timestamp.isoformat(),
            "target_timestamp": p.target_timestamp.isoformat(),
            "reference_price": p.reference_price,
            "predicted_direction": p.predicted_direction,
            "prob_up": p.prob_up,
            "model_agreement": p.model_agreement,
            "is_matured": p.is_matured,
            "actual_price": p.actual_price,
            "actual_return_pct": round(p.actual_return * 100, 2) if p.actual_return is not None else None,
            "was_direction_correct": p.was_direction_correct,
        }
        for p, s in all_preds
    ]

    return {
        "models": model_rows,
        "matured_summary": {
            "matured_count": len(matured_preds),
            "pending_count": len(all_preds) - len(matured_preds),
            "realized_directional_accuracy_pct": matured_acc,
        },
        "recent_predictions": recent_outcomes,
    }


@router.post("/evaluate-maturity")
def trigger_maturity_evaluation(db: Session = Depends(get_db)):
    return evaluate_matured_predictions(db)


@router.get("/accuracy-dashboard")
def get_accuracy_dashboard(db: Session = Depends(get_db)):
    return build_accuracy_dashboard(db)


@router.get("/ledger")
def get_prediction_ledger(limit: int = 100, db: Session = Depends(get_db)):
    return compute_ledger_analytics(db, limit=limit)


@router.post("/walk-forward")
def run_walk_forward(payload: WalkForwardRequest, db: Session = Depends(get_db)):
    stk, exch = resolve_stock(db, payload.symbol, payload.exchange)
    df, freshness = load_candles_df(db, stk, exch.code, timeframe=payload.timeframe, limit=750)
    if df.empty or len(df) < 150:
        raise HTTPException(
            status_code=400,
            detail=f"Insufficient historical bars ({len(df)}) for walk-forward validation on {stk.symbol} ({payload.timeframe}).",
        )
    src = str(df["data_source"].iloc[-1]) if "data_source" in df.columns else freshness.value
    return run_walk_forward_validation(
        df,
        symbol=stk.symbol,
        timeframe=payload.timeframe,
        horizon=payload.horizon,
        n_folds=payload.n_folds,
        data_source=src,
    )
