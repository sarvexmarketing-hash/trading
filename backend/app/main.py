"""AegisQuant AI FastAPI Application Entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.core.rate_limit import RateLimitMiddleware
from app.db.session import ensure_runtime_db_bootstrapped

settings = get_settings()
configure_logging(settings.DEBUG)
logger = get_logger(__name__)

_router_import_error: str | None = None
try:
    from app.api.v1.router import api_router
except Exception as exc:  # pragma: no cover - diagnostic fallback for serverless environments
    api_router = None
    _router_import_error = f"{type(exc).__name__}: {exc}"
    logger.exception(f"Failed to load API router: {_router_import_error}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_runtime_db_bootstrapped()
    logger.info("AegisQuant AI backend initialized successfully.")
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

if api_router is not None:
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/health", tags=["Health"])
@app.get("/api/health", tags=["Health"])
def health_check():
    payload = {
        "status": "degraded" if _router_import_error else "ok",
        "service": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "live_execution_enabled": settings.ALLOW_LIVE_EXECUTION,
    }
    if _router_import_error:
        payload["router_error"] = _router_import_error
    return payload
