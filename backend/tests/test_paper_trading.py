"""Tests for Simulated Paper Trading Engine, Portfolio P&L, and Risk Vetoes."""

import pytest

from app.core.security import hash_password
from app.db.models import Stock, User
from app.market_data.ingestion import ingest_stock_history
from app.paper_trading.engine import compute_portfolio_summary, get_or_create_portfolio, place_paper_order


def test_paper_trading_buy_sell_and_risk_rejection(db_session):
    user = User(
        email="paper_test@aegisquant.local",
        full_name="Paper Tester",
        hashed_password=hash_password("SecurePass#123"),
        role="trader",
    )
    db_session.add(user)
    db_session.commit()

    stock = db_session.query(Stock).filter(Stock.symbol == "ITC").first()
    ingest_stock_history(db_session, stock, "NSE", timeframe="1d", lookback_days=100)

    # Buy 100 shares of ITC (~47,800 INR -> well within 15% of 1,000,000)
    buy_res = place_paper_order(db_session, user.id, "ITC", "BUY", quantity=100)
    assert buy_res["status"] == "FILLED"
    assert buy_res["is_paper"] is True

    pf = get_or_create_portfolio(db_session, user.id)
    summary = compute_portfolio_summary(db_session, pf)
    assert len(summary["positions"]) == 1
    assert summary["positions"][0]["quantity"] == 100

    # Attempt oversized order exceeding 15% max position limit (e.g., 1000 shares ~ 478k -> 47.8%)
    rej_res = place_paper_order(db_session, user.id, "ITC", "BUY", quantity=1000)
    assert rej_res["status"] == "REJECTED"
    assert "exceeds" in (rej_res["rejection_reason"] or "").lower()

    # Sell 50 shares
    sell_res = place_paper_order(db_session, user.id, "ITC", "SELL", quantity=50)
    assert sell_res["status"] == "FILLED"

    # Attempt to sell more than held -> ValueError
    with pytest.raises(ValueError):
        place_paper_order(db_session, user.id, "ITC", "SELL", quantity=200)
