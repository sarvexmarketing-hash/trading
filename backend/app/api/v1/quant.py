"""Phase 9 Advanced Quantitative Intelligence API Endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.helpers import load_candles_df, resolve_stock
from app.db.models import Exchange, Stock
from app.db.session import get_db
from app.quant.experiments import list_experiments, run_phase9_experiment
from app.quant.options import analyze_options_chain
from app.quant.regime import detect_market_regimes, evaluate_regimes_historically
from app.quant.sector import compute_sector_intelligence
from app.quant.trade_selection import rank_trade_opportunities
from app.quant.volatility import forecast_volatility

router = APIRouter(prefix="/quant", tags=["Quantitative Intelligence"])


class RunExperimentRequest(BaseModel):
    symbol: str = "RELIANCE"
    exchange: str = "NSE"
    horizon: str = "1d"
    horizon_bars: int = 1


@router.get("/regimes")
def get_market_regimes(
    symbol: str = Query(default="NIFTY50"),
    exchange: str = Query(default="NSE"),
    db: Session = Depends(get_db),
):
    stk, exch = resolve_stock(db, symbol, exchange)
    df, freshness = load_candles_df(db, stk, exch.code, timeframe="1d", limit=500)
    if df.empty or len(df) < 60:
        raise HTTPException(status_code=503, detail=f"Insufficient historical data for regime detection ({freshness.value}).")

    sec_info = compute_sector_intelligence(db, exchange=exch.code)
    breadth = sec_info.get("_breadth_series")
    reg_df = detect_market_regimes(df, breadth_series=breadth)
    result = evaluate_regimes_historically(reg_df)
    result["symbol"] = stk.symbol
    result["data_freshness"] = freshness.value
    return result


@router.get("/sectors")
def get_sector_rotation(
    exchange: str = Query(default="NSE"),
    db: Session = Depends(get_db),
):
    res = compute_sector_intelligence(db, exchange=exchange)
    res.pop("_breadth_series", None)
    return res


@router.get("/volatility/{symbol}")
def get_volatility_intelligence(
    symbol: str,
    exchange: str = Query(default="NSE"),
    db: Session = Depends(get_db),
):
    stk, exch = resolve_stock(db, symbol, exchange)
    df, freshness = load_candles_df(db, stk, exch.code, timeframe="1d", limit=400)
    if df.empty or len(df) < 40:
        raise HTTPException(status_code=503, detail=f"Insufficient data for volatility forecast ({freshness.value}).")
    fc = forecast_volatility(df)
    fc["symbol"] = stk.symbol
    fc["exchange"] = exch.code
    fc["data_freshness"] = freshness.value
    return fc


@router.get("/options/{symbol}")
def get_options_intelligence(symbol: str):
    """Returns options chain analytics ONLY when an authorized derivatives feed is present."""
    return analyze_options_chain(symbol, chain_contracts=None)


@router.get("/opportunities")
def get_quantitative_opportunities(
    exchange: str = Query(default="NSE"),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
):
    return rank_trade_opportunities(db, exchange=exchange, limit=limit)


@router.get("/experiments")
def get_experiments(limit: int = Query(default=30, ge=1, le=100), db: Session = Depends(get_db)):
    return {"experiments": list_experiments(db, limit=limit)}


@router.post("/experiments/run")
def execute_experiment(payload: RunExperimentRequest, db: Session = Depends(get_db)):
    stk, exch = resolve_stock(db, payload.symbol, payload.exchange)
    df, freshness = load_candles_df(db, stk, exch.code, timeframe="1d", limit=600)
    nifty_row = db.execute(
        select(Stock, Exchange)
        .join(Exchange, Stock.exchange_id == Exchange.id)
        .where(Stock.symbol == "NIFTY50", Exchange.code == exch.code)
        .limit(1)
    ).first()
    mkt_df = None
    if nifty_row:
        mkt_df, _ = load_candles_df(db, nifty_row[0], exch.code, timeframe="1d", limit=600)

    sec_info = compute_sector_intelligence(db, exchange=exch.code)
    breadth = sec_info.get("_breadth_series")

    try:
        res = run_phase9_experiment(
            db=db,
            ohlcv_df=df,
            market_df=mkt_df,
            symbol=stk.symbol,
            horizon=payload.horizon,
            horizon_bars=payload.horizon_bars,
            breadth_series=breadth,
        )
        res["data_freshness"] = freshness.value
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
