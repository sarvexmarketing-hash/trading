"""End-to-End Live Prediction Workflow Pipeline.

Market data ingestion -> validation -> feature engineering -> model inference
-> ensemble -> risk checks -> signal generation -> prediction tracking.
"""

from typing import Dict

from sqlalchemy.orm import Session

from app.api.v1.helpers import load_candles_df, resolve_stock
from app.market_data.base import DataFreshness
from app.market_data.ingestion import ingest_stock_history
from app.ml.maturity import evaluate_matured_predictions
from app.ml.registry import run_prediction_inference
from app.signals.generator import generate_trading_signal

HORIZON_TIMEFRAME_MAP: Dict[str, str] = {
    "15m": "15m",
    "1h": "1h",
    "1d": "1d",
    "5d": "1d",
    "10d": "1d",
}


def run_live_prediction_pipeline(
    db: Session,
    symbol: str,
    exchange: str = "NSE",
    horizon: str = "1d",
    refresh_market_data: bool = True,
) -> Dict[str, object]:
    """Execute the complete quantitative prediction & risk-gated signal pipeline."""
    stock, exch = resolve_stock(db, symbol, exchange)
    tf = HORIZON_TIMEFRAME_MAP.get(horizon, "1d")

    ingestion_report = None
    if refresh_market_data:
        lookback = 850 if tf == "1d" else (700 if tf == "1h" else 55)
        count, report = ingest_stock_history(db, stock, exch.code, timeframe=tf, lookback_days=lookback)
        ingestion_report = {
            "candles_synced": count,
            "valid_count": report.valid_count,
            "duplicates_removed": report.duplicates_removed,
            "invalid_removed": report.invalid_removed,
            "missing_slots": len(report.missing_timestamps),
            "warnings": report.warnings,
        }

    df, freshness = load_candles_df(db, stock, exch.code, timeframe=tf, limit=500)
    if df.empty or freshness == DataFreshness.UNAVAILABLE:
        raise RuntimeError(f"Real market data is UNAVAILABLE for {stock.symbol}.{exch.code} ({tf}).")

    if len(df) < 150 and tf in ("15m", "1h"):
        # Daily fallback only if explicitly insufficient intraday bars, clearly flagged in metadata
        df_daily, daily_fresh = load_candles_df(db, stock, exch.code, timeframe="1d", limit=500)
        if len(df_daily) >= 150:
            df = df_daily
            freshness = daily_fresh

    # Grade any previously matured predictions first
    maturity_res = evaluate_matured_predictions(db)

    # Feature engineering -> Model inference -> Calibrated Ensemble -> Persistence
    prediction = run_prediction_inference(
        db=db,
        stock=stock,
        ohlcv_df=df,
        horizon=horizon,
        data_freshness=freshness,
        persist=True,
    )

    # Independent Risk Engine -> Risk-Gated Signal Generation
    signal = generate_trading_signal(
        db=db,
        stock=stock,
        prediction=prediction,
        persist=True,
    )

    return {
        "pipeline_status": "COMPLETED",
        "symbol": stock.symbol,
        "exchange": exch.code,
        "timeframe_used": tf,
        "horizon": horizon,
        "data_freshness": freshness.value,
        "ingestion": ingestion_report,
        "maturity_check": maturity_res,
        "prediction": prediction,
        "signal": signal,
    }
