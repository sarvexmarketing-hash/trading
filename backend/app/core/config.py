"""Application configuration loaded from environment variables."""

import os
from functools import lru_cache
from typing import List, Optional
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    APP_NAME: str = "AegisQuant AI"
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    # Security
    SECRET_KEY: str = Field(
        default="dev-only-insecure-secret-change-in-production-64-chars-minimum",
        min_length=32,
    )
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    ALGORITHM: str = "HS256"
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
    ]
    RATE_LIMIT_PER_MINUTE: int = 120

    # Database
    DATABASE_URL: str = "postgresql+psycopg://trade_user:trade_pass@localhost:5432/trade_db"
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    TIMESCALEDB_ENABLED: bool = False

    # Redis & Celery
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    # Market Data & Execution Simulator (Live Execution MUST remain false)
    DEFAULT_MARKET_PROVIDER: str = "demo"
    ALLOW_LIVE_EXECUTION: bool = False
    STALE_DATA_THRESHOLD_INTRADAY_MINUTES: int = 15
    STALE_DATA_THRESHOLD_DAILY_HOURS: int = 36
    SIM_SPREAD_BPS: float = 3.0
    SIM_BASE_SLIPPAGE_BPS: float = 4.0
    SIM_IMPACT_COEFF_BPS: float = 12.0
    SIM_MAX_PARTICIPATION_RATE: float = 0.05
    SIM_ENFORCE_MARKET_SESSION: bool = True

    # ML & MLflow
    MLFLOW_TRACKING_URI: str = "sqlite:///./mlruns.db"
    MODEL_ARTIFACT_DIR: str = "./artifacts/models"
    ENABLE_FINBERT_HF: bool = False

    # Phase 15 Licensed Market Data Provider Config (loaded strictly from environment; empty by default)
    KITE_API_KEY: Optional[SecretStr] = None
    KITE_ACCESS_TOKEN: Optional[SecretStr] = None
    TRUEDATA_API_USER: Optional[str] = None
    TRUEDATA_API_PASSWORD: Optional[SecretStr] = None
    EODHD_API_TOKEN: Optional[SecretStr] = None
    NSE_AUTHORIZED_DROP_DIR: Optional[str] = None
    BSE_AUTHORIZED_DROP_DIR: Optional[str] = None
    CMIE_ARCHIVE_DIR: Optional[str] = None

    @model_validator(mode="after")
    def _configure_vercel_writable_paths(self) -> "Settings":
        """Use writable /tmp paths and SQLite fallback on Vercel when no hosted DB URL is bound."""
        if os.environ.get("VERCEL"):
            if self.DATABASE_URL.startswith("postgresql+psycopg://trade_user:trade_pass@localhost"):
                self.DATABASE_URL = "sqlite:////tmp/aegisquant_vercel.db"
            if self.MLFLOW_TRACKING_URI == "sqlite:///./mlruns.db":
                self.MLFLOW_TRACKING_URI = "sqlite:////tmp/mlruns.db"
            if self.MODEL_ARTIFACT_DIR == "./artifacts/models":
                self.MODEL_ARTIFACT_DIR = "/tmp/artifacts/models"
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
