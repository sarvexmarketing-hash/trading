"""SQLAlchemy engine and session management."""

import threading
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

_settings = get_settings()

engine_kwargs: dict = {
    "pool_pre_ping": True,
}
if _settings.DATABASE_URL.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    engine_kwargs["pool_size"] = _settings.DB_POOL_SIZE
    engine_kwargs["max_overflow"] = _settings.DB_MAX_OVERFLOW

engine = create_engine(_settings.DATABASE_URL, **engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

_bootstrap_lock = threading.Lock()
_bootstrapped = False


def ensure_runtime_db_bootstrapped() -> None:
    """Idempotently initialize schema and base seed data (safe for serverless ASGI without lifespan)."""
    global _bootstrapped
    if _bootstrapped:
        return
    with _bootstrap_lock:
        if _bootstrapped:
            return
        try:
            from app.db.base import Base
            from app.db.timescale import setup_timescaledb
            from app.market_data.ingestion import seed_exchanges_and_instruments
            from app.news.service import seed_and_score_demo_news

            Base.metadata.create_all(bind=engine)
            db = SessionLocal()
            try:
                setup_timescaledb(db)
                seed_exchanges_and_instruments(db)
                seed_and_score_demo_news(db)
            finally:
                db.close()
            _bootstrapped = True
        except Exception:
            # Allow retry if DB wasn't momentarily reachable
            pass


def get_db() -> Generator[Session, None, None]:
    ensure_runtime_db_bootstrapped()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
