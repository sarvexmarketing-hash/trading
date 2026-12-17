"""TimescaleDB hypertable, compression, and retention policy helpers."""

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


def setup_timescaledb(db: Session) -> bool:
    """Enable TimescaleDB hypertables and retention policies if extension is available."""
    settings = get_settings()
    if not settings.TIMESCALEDB_ENABLED:
        return False

    if db.bind and db.bind.dialect.name != "postgresql":
        return False

    try:
        ext_exists = db.execute(
            text("SELECT 1 FROM pg_available_extensions WHERE name = 'timescaledb'")
        ).scalar()
        if not ext_exists:
            logger.info("TimescaleDB extension not installed on PostgreSQL server; using standard PostgreSQL tables.")
            return False

        db.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;"))
        db.execute(
            text(
                "SELECT create_hypertable('historical_candles', 'timestamp', if_not_exists => TRUE, migrate_data => TRUE);"
            )
        )
        db.execute(
            text(
                "SELECT create_hypertable('technical_indicators', 'timestamp', if_not_exists => TRUE, migrate_data => TRUE);"
            )
        )
        db.execute(
            text(
                "SELECT add_retention_policy('historical_candles', INTERVAL '5 years', if_not_exists => TRUE);"
            )
        )
        db.commit()
        logger.info("TimescaleDB hypertables and retention policies configured.")
        return True
    except Exception as exc:
        db.rollback()
        logger.warning(f"Skipping TimescaleDB hypertable setup: {exc}")
        return False
