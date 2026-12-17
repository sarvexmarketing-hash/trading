"""Phase 10 Institutional Paper Trading, Execution Simulator, Risk, Ledger & Alerting Tests."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.alerts.service import list_alerts
from app.core.security import hash_password
from app.db.models import AlertNotification, MarketSnapshot, PredictionLedger, PredictionOutcome, RiskEvent, Stock, User
from app.main import app
from app.market_data.calendar import UTC
from app.market_data.ingestion import ingest_stock_history
from app.ml.ledger import compute_ledger_analytics, evaluate_ledger_outcomes, record_ledger_entry
from app.paper_trading.engine import (
    cancel_paper_order,
    compute_portfolio_summary,
    get_or_create_portfolio,
    place_paper_order,
    sweep_open_orders,
)
from app.paper_trading.simulator import ExecutionAssumptions, ExecutionSimulator
from app.risk.engine import PortfolioState, RiskEngine, RiskPolicy

IST = ZoneInfo("Asia/Kolkata")


def _make_user(db_session, email: str) -> User:
    u = User(
        email=email,
        full_name="Phase10 Tester",
        hashed_password=hash_password("SecurePass#123"),
        role="trader",
    )
    db_session.add(u)
    db_session.commit()
    db_session.refresh(u)
    return u


def test_execution_simulator_fees_slippage_partial_holiday_and_stale():
    sim = ExecutionSimulator(
        ExecutionAssumptions(
            spread_bps=3.0,
            base_slippage_bps=4.0,
            impact_coeff_bps=12.0,
            max_participation_rate=0.05,
            enforce_market_session=True,
        )
    )

    # 1. NSE Republic Day Holiday (2026-01-26) -> REJECTED
    holiday_dt = datetime(2026, 1, 26, 11, 0, tzinfo=IST).astimezone(UTC)
    hol = sim.simulate_execution("BUY", "MARKET", 100, 1000.0, "LIVE", exchange="NSE", sim_time=holiday_dt)
    assert hol.outcome == "REJECTED"
    assert "holiday" in (hol.reason or "").lower()

    # 2. After hours (2026-02-02 18:00 IST) -> queued OPEN
    closed_dt = datetime(2026, 2, 2, 18, 0, tzinfo=IST).astimezone(UTC)
    cls = sim.simulate_execution("BUY", "MARKET", 100, 1000.0, "LIVE", exchange="NSE", sim_time=closed_dt)
    assert cls.outcome == "OPEN"
    assert cls.fill_quantity == 0

    # 3. Stale market data -> REJECTED
    open_dt = datetime(2026, 2, 2, 11, 30, tzinfo=IST).astimezone(UTC)
    stale = sim.simulate_execution("BUY", "MARKET", 100, 1000.0, "STALE", exchange="NSE", sim_time=open_dt)
    assert stale.outcome == "REJECTED"

    # 4. Zero liquidity volume -> FAILED
    zero_vol = sim.simulate_execution(
        "BUY", "MARKET", 100, 1000.0, "LIVE", exchange="NSE", available_volume=0, sim_time=open_dt
    )
    assert zero_vol.outcome == "FAILED"

    # 5. Partial fill due to 5% participation on 1000 shares bar volume (max 50 filled, 150 remaining)
    part = sim.simulate_execution(
        "BUY", "MARKET", 200, 1000.0, "LIVE", exchange="NSE", available_volume=1000, sim_time=open_dt
    )
    assert part.outcome == "PARTIAL"
    assert part.is_partial is True
    assert part.fill_quantity == 50
    assert part.remaining_quantity == 150
    assert part.fill_price > 1000.0
    assert part.total_charges_inr > 0
    assert part.brokerage_inr <= 20.0
    assert part.statutory_charges_inr > 0


def test_paper_order_lifecycle_partial_cancel_sl_target_and_accounting(db_session):
    user = _make_user(db_session, "p10_lifecycle@aegisquant.local")
    stock = db_session.query(Stock).filter(Stock.symbol == "RELIANCE").first()
    ingest_stock_history(db_session, stock, "NSE", timeframe="1d", lookback_days=120)

    open_dt = datetime(2026, 2, 2, 11, 0, tzinfo=IST).astimezone(UTC)
    closed_dt = datetime(2026, 2, 2, 20, 0, tzinfo=IST).astimezone(UTC)

    # Queued order outside session stays OPEN then cancels cleanly
    queued = place_paper_order(
        db_session, user.id, "RELIANCE", "BUY", quantity=5, order_type="MARKET", sim_time=closed_dt, enforce_session=True
    )
    assert queued["status"] == "OPEN"
    cancelled = cancel_paper_order(db_session, user.id, queued["order_id"])
    assert cancelled["status"] == "CANCELLED"

    # Partial fill at OPEN session (available_volume=100 -> 5% = 5 shares out of 10 requested)
    part_res = place_paper_order(
        db_session,
        user.id,
        "RELIANCE",
        "BUY",
        quantity=10,
        order_type="MARKET",
        stop_loss=900.0,
        target_price=5000.0,
        available_volume=100,
        sim_time=open_dt,
        enforce_session=True,
    )
    assert part_res["status"] == "PARTIAL"
    assert part_res["filled_quantity"] == 5
    assert part_res["remaining_quantity"] == 5

    # Sweep remaining 5 shares with larger volume
    sweep_res = sweep_open_orders(db_session, user.id, sim_time=open_dt, available_volume=500)
    assert sweep_res["matched_open_orders"] == 1

    pf = get_or_create_portfolio(db_session, user.id)
    summary = compute_portfolio_summary(db_session, pf)
    assert summary["positions"][0]["quantity"] == 10
    assert summary["cash_balance"] < 1_000_000.0

    # Simulate stop-loss trigger by lowering snapshot price below stop_loss=900
    snap = (
        db_session.query(MarketSnapshot)
        .filter(MarketSnapshot.stock_id == stock.id)
        .order_by(MarketSnapshot.timestamp.desc())
        .first()
    )
    snap.last_price = 850.0
    db_session.commit()

    sl_sweep = sweep_open_orders(db_session, user.id, sim_time=open_dt)
    assert sl_sweep["stop_losses_triggered"] == 1
    alerts = list_alerts(db_session, user_id=user.id)
    assert any(a["alert_type"] == "STOP_LOSS_HIT" for a in alerts)


def test_risk_consecutive_losses_correlation_and_regime_safety(db_session):
    policy = RiskPolicy(
        max_consecutive_losses=3,
        max_correlated_positions=1,
        disable_low_vol_signals=True,
        disable_midcap_signals=True,
    )
    eng = RiskEngine(policy)

    # 1. Consecutive losses blocks BUY
    pf_loss = PortfolioState(
        total_equity=1_000_000.0,
        cash_balance=900_000.0,
        current_exposure=100_000.0,
        daily_pnl=0.0,
        peak_equity=1_000_000.0,
        sector_exposures={},
        open_symbols=[],
        consecutive_losses=3,
    )
    ev1 = eng.evaluate_trade_or_signal(
        pf_loss, "INFY", "IT", "BUY", 1500.0, 1450.0, 1600.0, 20.0, 22.0, "LIVE", requested_quantity=10
    )
    assert ev1.approved is False
    assert any("consecutive loss" in r.lower() for r in ev1.rejection_reasons)

    # 2. High correlation (>=0.80) blocks BUY
    rets = [0.01 * ((-1) ** i) + 0.002 * i for i in range(25)]
    pf_corr = PortfolioState(
        total_equity=1_000_000.0,
        cash_balance=900_000.0,
        current_exposure=100_000.0,
        daily_pnl=0.0,
        peak_equity=1_000_000.0,
        sector_exposures={"IT": 100_000.0},
        open_symbols=["TCS"],
        symbol_returns_map={"TCS": rets},
    )
    ev2 = eng.evaluate_trade_or_signal(
        pf_corr,
        "INFY",
        "IT",
        "BUY",
        1500.0,
        1450.0,
        1600.0,
        20.0,
        22.0,
        "LIVE",
        requested_quantity=10,
        candidate_returns=rets,
    )
    assert ev2.approved is False
    assert any("correlation guard" in r.lower() for r in ev2.rejection_reasons)

    # 3. Phase 9 Regime Safety blocks LOW_VOLATILITY & MIDCAP BUY
    pf_ok = PortfolioState(1_000_000.0, 1_000_000.0, 0.0, 0.0, 1_000_000.0, {}, [])
    ev_lv = eng.evaluate_trade_or_signal(
        pf_ok,
        "TCS",
        "IT",
        "BUY",
        3500.0,
        3400.0,
        3700.0,
        35.0,
        14.0,
        "LIVE",
        requested_quantity=5,
        market_regime="SIDEWAYS_LOW_VOLATILITY",
    )
    assert ev_lv.approved is False
    assert ev_lv.regime_safety_blocked is True

    ev_mc = eng.evaluate_trade_or_signal(
        pf_ok,
        "HAL",
        "Defense",
        "BUY",
        4000.0,
        3900.0,
        4250.0,
        50.0,
        25.0,
        "LIVE",
        requested_quantity=5,
        index_membership="NIFTY MIDCAP 100",
    )
    assert ev_mc.approved is False
    assert ev_mc.regime_safety_blocked is True


def test_immutable_prediction_ledger_and_degradation_alert(db_session):
    stock = db_session.query(Stock).filter(Stock.symbol == "INFY").first()
    ingest_stock_history(db_session, stock, "NSE", timeframe="1d", lookback_days=60)

    # Record 12 past wrong entries whose target_timestamp already matured so degradation triggers
    base_ts = datetime.now(UTC) - timedelta(days=5)
    inserted, _ = ingest_stock_history(db_session, stock, "NSE", timeframe="1d", lookback_days=60)
    assert inserted > 10

    for i in range(12):
        # Deliberately predict opposite of realized candle movement when possible, or force wrong prob
        led = record_ledger_entry(
            db_session,
            stock,
            {
                "horizon": "1d",
                "prediction_timestamp": (base_ts - timedelta(days=20 - i)).isoformat(),
                "target_timestamp": (base_ts - timedelta(days=19 - i)).isoformat(),
                "reference_price": 1_000_000.0,  # artificially high entry so actual return is huge negative while predicting UP
                "predicted_direction": "UP",
                "prob_up": 0.90,
                "expected_return_low_pct": 1.0,
                "expected_return_high_pct": 2.0,
                "confidence_flag": "NORMAL",
                "regime": "TRENDING_BULL",
                "data_source": "demo_fixture",
                "data_freshness": "DEMO",
            },
            model_version="degraded_test_v1",
        )
        assert isinstance(led, PredictionLedger)

    # Plus 1 future immature entry that must remain un-evaluated
    record_ledger_entry(
        db_session,
        stock,
        {
            "horizon": "5d",
            "prediction_timestamp": datetime.now(UTC).isoformat(),
            "target_timestamp": (datetime.now(UTC) + timedelta(days=5)).isoformat(),
            "reference_price": 1500.0,
            "predicted_direction": "UP",
            "prob_up": 0.60,
            "expected_return_low_pct": 0.5,
            "expected_return_high_pct": 2.0,
            "confidence_flag": "NORMAL",
            "regime": "TRENDING_BULL",
        },
        model_version="degraded_test_v1",
    )

    res = evaluate_ledger_outcomes(db_session)
    assert res["evaluated_count"] >= 10
    assert any(d["model_version"] == "degraded_test_v1" for d in res["degraded_models"])

    analytics = compute_ledger_analytics(db_session)
    assert analytics["summary"]["pending_immature_count"] >= 1
    assert analytics["summary"]["brier_score"] is not None
    assert "TRENDING_BULL" in analytics["by_regime"]

    deg_alerts = db_session.query(AlertNotification).filter(AlertNotification.alert_type == "MODEL_DEGRADATION").all()
    assert len(deg_alerts) >= 1


def test_phase10_api_authorization_and_endpoints(client):
    # RBAC / Auth required on private Phase 10 routes
    assert client.get("/api/v1/alerts").status_code == 401
    assert client.get("/api/v1/paper-trading/executions").status_code == 401
    assert client.get("/api/v1/paper-trading/strategies").status_code == 401
    assert client.get("/api/v1/risk/events").status_code == 401

    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "p10api@aegisquant.in", "password": "Password#123", "full_name": "P10 User"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # Executions, equity-curve, strategies, ledger, alerts & preferences
    ord_res = client.post(
        "/api/v1/paper-trading/orders",
        headers=headers,
        json={"symbol": "TCS", "side": "BUY", "quantity": 5, "order_type": "MARKET"},
    )
    assert ord_res.status_code == 200
    assert ord_res.json()["status"] == "FILLED"

    execs = client.get("/api/v1/paper-trading/executions", headers=headers)
    assert execs.status_code == 200
    assert len(execs.json()["executions"]) >= 1

    curve = client.get("/api/v1/paper-trading/equity-curve", headers=headers)
    assert curve.status_code == 200
    assert len(curve.json()["snapshots"]) >= 1

    strats = client.get("/api/v1/paper-trading/strategies", headers=headers)
    assert strats.status_code == 200
    assert "live_paper_strategies" in strats.json()

    alerts_res = client.get("/api/v1/alerts", headers=headers)
    assert alerts_res.status_code == 200
    assert len(alerts_res.json()["alerts"]) >= 1

    ack = client.post("/api/v1/alerts/read", headers=headers)
    assert ack.status_code == 200

    prefs = client.put(
        "/api/v1/alerts/preferences",
        headers=headers,
        json={
            "on_paper_trade": True,
            "on_order_rejection": True,
            "on_stop_loss_target": True,
            "on_risk_breach": True,
            "on_stale_data": True,
            "on_provider_outage": True,
            "on_model_degradation": False,
        },
    )
    assert prefs.status_code == 200
    assert prefs.json()["on_model_degradation"] is False

    assert client.get("/api/v1/models/ledger").status_code == 200
    assert client.get("/api/v1/market/reliability").status_code == 200
    assert client.get("/api/v1/risk/events", headers=headers).status_code == 200
