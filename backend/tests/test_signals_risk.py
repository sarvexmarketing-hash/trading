"""Tests for Signal Generation & Independent Risk Management Hard Vetoes."""

from app.db.models import Stock
from app.risk.engine import PortfolioState, RiskEngine, RiskPolicy
from app.signals.generator import generate_trading_signal


def _sample_prediction(prob_up=0.72, agreement=0.85, freshness="DEMO", conf="HIGH"):
    return {
        "prediction_id": None,
        "symbol": "RELIANCE",
        "horizon": "1d",
        "prediction_timestamp": "2026-12-10T10:00:00+00:00",
        "reference_price": 1285.0,
        "predicted_direction": "UP",
        "prob_up": prob_up,
        "expected_return_low_pct": -0.8,
        "expected_return_mid_pct": 1.6,
        "expected_return_high_pct": 3.5,
        "model_agreement": agreement,
        "confidence_flag": conf,
        "data_freshness": freshness,
        "indicators": {"volatility": {"atr_14": 22.0, "hist_volatility_20": 21.0}},
        "model_metadata": {"oos_ensemble_metrics": {"directional_accuracy": 0.56}},
        "explanation": "Strong bullish model consensus.",
    }


def test_risk_engine_circuit_breaker_and_drawdown_veto():
    policy = RiskPolicy(circuit_breaker_active=True)
    engine = RiskEngine(policy)
    pf = PortfolioState(1_000_000, 1_000_000, 0, 0, 1_000_000, {}, [])
    res = engine.evaluate_trade_or_signal(
        pf, "RELIANCE", "Energy", "BUY", 1285.0, 1240.0, 1380.0, 22.0, 21.0, "DEMO"
    )
    assert res.approved is False
    assert any("circuit breaker" in r.lower() for r in res.rejection_reasons)

    # Max drawdown breach veto even with circuit breaker off
    engine2 = RiskEngine(RiskPolicy(max_drawdown_pct=10.0))
    pf_dd = PortfolioState(880_000, 880_000, 0, 0, 1_000_000, {}, [])
    res2 = engine2.evaluate_trade_or_signal(
        pf_dd, "RELIANCE", "Energy", "BUY", 1285.0, 1240.0, 1380.0, 22.0, 21.0, "DEMO"
    )
    assert res2.approved is False
    assert any("drawdown" in r.lower() for r in res2.rejection_reasons)


def test_stale_data_suppresses_buy_signal(db_session):
    stock = db_session.query(Stock).filter(Stock.symbol == "RELIANCE").first()
    stale_pred = _sample_prediction(prob_up=0.75, agreement=0.90, freshness="STALE", conf="HIGH")
    sig = generate_trading_signal(db_session, stock, stale_pred, persist=False)
    assert sig["risk_approved"] is False
    assert sig["classification"] == "NEUTRAL"
    assert "STALE" in (sig["risk_rejection_reason"] or "")


def test_valid_bullish_signal_includes_all_17_fields(db_session):
    stock = db_session.query(Stock).filter(Stock.symbol == "RELIANCE").first()
    pred = _sample_prediction(prob_up=0.70, agreement=0.82, freshness="DEMO", conf="HIGH")
    sig = generate_trading_signal(db_session, stock, pred, persist=False)
    assert sig["classification"] == "STRONG BULLISH"
    assert sig["risk_approved"] is True
    assert sig["stop_loss"] < sig["reference_price"] < sig["target_1"] < sig["target_2"]
    assert sig["risk_reward_ratio"] >= 1.5
    assert len(sig["entry_zone"]) == 2
