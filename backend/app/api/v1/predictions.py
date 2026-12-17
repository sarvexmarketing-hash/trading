"""AI Predictions Endpoints (Stock-level & Market-wide)."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.v1.helpers import load_candles_df, resolve_stock
from app.db.models import Exchange, Prediction, Stock
from app.db.session import get_db
from app.ml.pipeline import run_live_prediction_pipeline
from app.ml.registry import run_prediction_inference

router = APIRouter(prefix="/predictions", tags=["AI Predictions"])


@router.post("/pipeline/{symbol}")
def execute_prediction_pipeline(
    symbol: str,
    exchange: str = Query(default="NSE"),
    horizon: str = Query(default="1d"),
    refresh_market_data: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    try:
        return run_live_prediction_pipeline(
            db=db,
            symbol=symbol,
            exchange=exchange,
            horizon=horizon,
            refresh_market_data=refresh_market_data,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/market")
def get_market_predictions(
    horizon: str = Query(default="1d"),
    limit: int = Query(default=15, ge=1, le=50),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Prediction, Stock)
        .join(Stock, Prediction.stock_id == Stock.id)
        .where(Prediction.horizon == horizon)
        .order_by(desc(Prediction.prediction_timestamp))
        .limit(limit * 2)
    ).all()

    seen = set()
    items = []
    for pred, stk in rows:
        if stk.symbol in seen:
            continue
        seen.add(stk.symbol)
        items.append(
            {
                "prediction_id": str(pred.id),
                "symbol": stk.symbol,
                "name": stk.name,
                "sector": stk.sector,
                "horizon": pred.horizon,
                "reference_price": pred.reference_price,
                "predicted_direction": pred.predicted_direction,
                "prob_up": pred.prob_up,
                "expected_return_low_pct": round(pred.expected_return_low * 100, 2),
                "expected_return_mid_pct": round(pred.expected_return_mid * 100, 2),
                "expected_return_high_pct": round(pred.expected_return_high * 100, 2),
                "model_agreement": pred.model_agreement,
                "confidence_flag": pred.confidence_flag,
                "data_freshness": pred.data_freshness,
                "prediction_timestamp": pred.prediction_timestamp.isoformat(),
                "target_timestamp": pred.target_timestamp.isoformat(),
                "is_matured": pred.is_matured,
                "actual_return_pct": round(pred.actual_return * 100, 2) if pred.actual_return is not None else None,
                "was_direction_correct": pred.was_direction_correct,
                "explanation": pred.explanation,
            }
        )
        if len(items) >= limit:
            break

    # If DB has fewer predictions yet, generate for top NIFTY stocks
    if not items:
        stocks = db.execute(
            select(Stock, Exchange)
            .join(Exchange, Stock.exchange_id == Exchange.id)
            .where(Exchange.code == "NSE", Stock.instrument_type == "EQUITY")
            .limit(6)
        ).all()
        for stk, exch in stocks:
            df, freshness = load_candles_df(db, stk, exch.code, timeframe="1d", limit=500)
            if len(df) >= 150:
                res = run_prediction_inference(db, stk, df, horizon=horizon, data_freshness=freshness, persist=True)
                items.append(
                    {
                        "prediction_id": res["prediction_id"],
                        "symbol": stk.symbol,
                        "name": stk.name,
                        "sector": stk.sector,
                        "horizon": horizon,
                        "reference_price": res["reference_price"],
                        "predicted_direction": res["predicted_direction"],
                        "prob_up": res["prob_up"],
                        "expected_return_low_pct": res["expected_return_low_pct"],
                        "expected_return_mid_pct": res["expected_return_mid_pct"],
                        "expected_return_high_pct": res["expected_return_high_pct"],
                        "model_agreement": res["model_agreement"],
                        "confidence_flag": res["confidence_flag"],
                        "data_freshness": res["data_freshness"],
                        "prediction_timestamp": res["prediction_timestamp"],
                        "target_timestamp": res["target_timestamp"],
                        "is_matured": False,
                        "actual_return_pct": None,
                        "was_direction_correct": None,
                        "explanation": res["explanation"],
                    }
                )

    return {"horizon": horizon, "count": len(items), "predictions": items}


@router.get("/{symbol}")
def get_stock_prediction(
    symbol: str,
    exchange: str = Query(default="NSE"),
    horizon: str = Query(default="1d"),
    refresh: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    stk, exch = resolve_stock(db, symbol, exchange)
    tf = "15m" if horizon == "15m" else ("1h" if horizon == "1h" else "1d")
    df, freshness = load_candles_df(db, stk, exch.code, timeframe=tf, limit=500)
    if len(df) < 150:
        # Use daily series if intraday lookback is shorter than 150 bars
        df, freshness = load_candles_df(db, stk, exch.code, timeframe="1d", limit=500)

    pred = run_prediction_inference(db, stk, df, horizon=horizon, data_freshness=freshness, persist=refresh)

    # Also include historical prediction outcomes for this symbol
    history_rows = db.execute(
        select(Prediction)
        .where(Prediction.stock_id == stk.id)
        .order_by(desc(Prediction.prediction_timestamp))
        .limit(15)
    ).scalars().all()
    pred["historical_predictions"] = [
        {
            "id": str(p.id),
            "horizon": p.horizon,
            "prediction_timestamp": p.prediction_timestamp.isoformat(),
            "target_timestamp": p.target_timestamp.isoformat(),
            "reference_price": p.reference_price,
            "predicted_direction": p.predicted_direction,
            "prob_up": p.prob_up,
            "is_matured": p.is_matured,
            "actual_price": p.actual_price,
            "actual_return_pct": round(p.actual_return * 100, 2) if p.actual_return is not None else None,
            "was_direction_correct": p.was_direction_correct,
        }
        for p in history_rows
    ]
    return pred
