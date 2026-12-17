"""Phase 8 Tests: Reliability, Scanner, Walk-Forward Validation, Live Pipeline & Accuracy Dashboard."""

from datetime import datetime, timedelta
import pandas as pd
import pytest

from app.market_data.base import CandleDTO, DataFreshness
from app.market_data.calendar import UTC
from app.market_data.providers.demo_provider import DemoMarketDataProvider
from app.market_data.reliability import ProviderMonitor
from app.market_data.validator import ValidationReport
from app.ml.maturity import build_accuracy_dashboard
from app.ml.walk_forward import run_walk_forward_validation
from app.scanner.service import scan_nse_universe


def test_provider_monitor_retry_and_consistency_alerts():
    mon = ProviderMonitor()
    attempts = {"n": 0}

    def flaky():
        attempts["n"] += 1
        if attempts["n"] < 2:
            raise RuntimeError("transient 503")
        return "ok"

    assert mon.execute_with_retry("yahoo_finance_delayed", flaky, max_retries=2, backoff_seconds=0.01) == "ok"
    assert mon.summary()["providers"][0]["status"] == "HEALTHY"

    def always_fail():
        raise RuntimeError("upstream down")

    with pytest.raises(RuntimeError):
        mon.execute_with_retry("broken_feed", always_fail, max_retries=1, backoff_seconds=0.01)

    t0 = datetime(2026, 12, 1, tzinfo=UTC)
    c1 = CandleDTO("RELIANCE", "NSE", "1d", t0, 100, 102, 99, 101, 1000, 100, "test")
    c2 = CandleDTO("RELIANCE", "NSE", "1d", t0 + timedelta(days=1), 101, 140, 100, 138, 5000, 125, "test")  # >25% jump
    alerts = mon.run_consistency_checks(
        "RELIANCE",
        [c1, c2],
        ValidationReport(2, 2, 0, 0, [t0 + timedelta(days=2)], []),
        DataFreshness.STALE,
    )
    cats = {a.category for a in alerts}
    assert {"STALE_DATA", "MISSING_CANDLES", "CONSISTENCY"}.issubset(cats)


def test_walk_forward_validation_full_metrics():
    prov = DemoMarketDataProvider()
    end = datetime(2026, 12, 10, tzinfo=UTC)
    candles = prov.fetch_candles("INFY", "NSE", "1d", end - timedelta(days=650), end)
    df = pd.DataFrame([c.__dict__ for c in candles])

    res = run_walk_forward_validation(df, symbol="INFY", timeframe="1d", horizon="1d", n_folds=3, data_source="demo_nse_fixture")
    assert res["is_real_market_data"] is False
    assert set(res["models"].keys()) == {
        "baseline_naive", "baseline_hist", "xgboost", "lightgbm", "lstm", "transformer", "ensemble"
    }
    ens = res["models"]["ensemble"]
    for key in ("directional_accuracy", "precision", "recall", "f1_score", "brier_score", "ece", "mae", "return_rmse", "oos_net_return_pct"):
        assert key in ens


def test_scanner_and_accuracy_dashboard_endpoints(client):
    scan = client.get("/api/v1/scanner?exchange=NSE&limit=15")
    assert scan.status_code == 200
    body = scan.json()
    assert body["scanned_count"] > 10
    assert "STRONG_BULLISH_MOMENTUM" in body["category_counts"]

    rel = client.get("/api/v1/market/reliability")
    assert rel.status_code == 200
    assert "market_session_nse" in rel.json()

    pipe = client.post("/api/v1/predictions/pipeline/RELIANCE?horizon=1d&refresh_market_data=false")
    assert pipe.status_code == 200
    assert pipe.json()["pipeline_status"] == "COMPLETED"
    assert pipe.json()["signal"]["symbol"] == "RELIANCE"

    acc = client.get("/api/v1/models/accuracy-dashboard")
    assert acc.status_code == 200
    assert "summary" in acc.json()
    assert "confidence_calibration" in acc.json()

    wf = client.post("/api/v1/models/walk-forward", json={"symbol": "RELIANCE", "timeframe": "1d", "horizon": "1d", "n_folds": 2})
    assert wf.status_code == 200
    assert "ensemble" in wf.json()["models"]


def test_real_provider_failure_never_falls_back_to_demo(monkeypatch, db_session):
    from app.api.v1 import helpers
    from app.db.models import Stock

    class FailingProvider:
        provider_name = "broken_real_feed"
        default_freshness = DataFreshness.DELAYED
        is_synthetic = False

        def fetch_candles(self, *args, **kwargs):
            raise ConnectionError("Exchange feed unreachable")

        def fetch_snapshot(self, *args, **kwargs):
            raise ConnectionError("Exchange feed unreachable")

    monkeypatch.setattr(helpers, "get_provider", lambda name=None: FailingProvider())
    stk = db_session.query(Stock).filter(Stock.symbol == "HAL").first()
    df, freshness = helpers.load_candles_df(db_session, stk, "NSE", timeframe="1wk", limit=100)
    assert df.empty
    assert freshness == DataFreshness.UNAVAILABLE
