"""AegisQuant AI FastAPI Application Entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.core.rate_limit import RateLimitMiddleware
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.db.timescale import setup_timescaledb
from app.market_data.ingestion import seed_exchanges_and_instruments
from app.news.service import seed_and_score_demo_news

settings = get_settings()
configure_logging(settings.DEBUG)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            setup_timescaledb(db)
            seed_exchanges_and_instruments(db)
            seed_and_score_demo_news(db)
        finally:
            db.close()
        logger.info("AegisQuant AI backend initialized successfully.")
    except Exception as exc:
        logger.warning(f"Startup DB initialization note: {exc}")
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Institutional AI-Powered Stock Intelligence, Quantitative Prediction & Risk Analytics API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
app.add_middleware(RateLimitMiddleware, requests_per_minute=settings.RATE_LIMIT_PER_MINUTE)

app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/health", tags=["Health"])
@app.get("/api/health", tags=["Health"])
def health_check():
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "live_execution_enabled": settings.ALLOW_LIVE_EXECUTION,
    }
