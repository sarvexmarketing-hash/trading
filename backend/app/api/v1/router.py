"""API v1 Root Router."""

from fastapi import APIRouter

from app.api.v1 import (
    alerts,
    auth,
    backtests,
    market,
    market_data_foundation,
    models,
    news,
    paper_trading,
    predictions,
    quant,
    quant_governance,
    quant_research,
    risk,
    scanner,
    signals,
    stocks,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(market.router)
api_router.include_router(market_data_foundation.router)
api_router.include_router(stocks.router)
api_router.include_router(scanner.router)
api_router.include_router(predictions.router)
api_router.include_router(signals.router)
api_router.include_router(backtests.router)
api_router.include_router(paper_trading.router)
api_router.include_router(news.router)
api_router.include_router(models.router)
api_router.include_router(quant.router)
api_router.include_router(quant_research.router)
api_router.include_router(quant_governance.router)
api_router.include_router(risk.router)
api_router.include_router(alerts.router)
