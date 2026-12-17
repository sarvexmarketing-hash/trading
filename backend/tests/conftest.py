"""Pytest fixtures using isolated temporary SQLite/PostgreSQL and temp ML artifact dir."""

import os
from pathlib import Path
import tempfile

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import xgboost  # noqa: F401
import lightgbm  # noqa: F401
import torch

torch.set_num_threads(1)
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Configure test environment before importing app modules
_tmp_dir = tempfile.mkdtemp(prefix="aegisquant_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_dir}/test_trade.db"
os.environ["MODEL_ARTIFACT_DIR"] = f"{_tmp_dir}/models"
os.environ["MLFLOW_TRACKING_URI"] = f"sqlite:///{_tmp_dir}/mlruns.db"
os.environ["TIMESCALEDB_ENABLED"] = "false"
os.environ["DEFAULT_MARKET_PROVIDER"] = "demo"
os.environ["SECRET_KEY"] = "test-secret-key-must-be-at-least-32-chars-long"

from app.core.config import get_settings
get_settings.cache_clear()

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.market_data.ingestion import seed_exchanges_and_instruments
from app.news.service import seed_and_score_demo_news

TEST_ENGINE = create_engine(
    os.environ["DATABASE_URL"],
    connect_args={"check_same_thread": False},
)
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=TEST_ENGINE)


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    Base.metadata.create_all(bind=TEST_ENGINE)
    db = TestSessionLocal()
    try:
        seed_exchanges_and_instruments(db)
        seed_and_score_demo_news(db)
    finally:
        db.close()
    yield
    Base.metadata.drop_all(bind=TEST_ENGINE)


@pytest.fixture()
def db_session():
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def client(db_session):
    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    from fastapi.testclient import TestClient

    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()
