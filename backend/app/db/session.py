"""SQLAlchemy engine and session management."""

from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

_settings = get_settings()

engine_kwargs: dict = {
    "pool_pre_ping": True,
}
if not _settings.DATABASE_URL.startswith("sqlite"):
    engine_kwargs["pool_size"] = _settings.DB_POOL_SIZE
    engine_kwargs["max_overflow"] = _settings.DB_MAX_OVERFLOW

engine = create_engine(_settings.DATABASE_URL, **engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
