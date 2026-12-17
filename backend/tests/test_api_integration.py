"""End-to-End API Integration Tests using FastAPI TestClient."""


def test_health_and_auth_and_endpoints(client):
    # 1. Health check
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["live_execution_enabled"] is False

    # 2. Protected portfolio route requires JWT
    r_unauth = client.get("/api/v1/portfolio")
    assert r_unauth.status_code == 401

    # 3. Register new user
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "e2e_quant@aegisquant.in",
            "full_name": "E2E Quant User",
            "password": "StrongPassword#2026",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 4. Market overview & stocks
    ov = client.get("/api/v1/market/overview")
    assert ov.status_code == 200
    assert ov.json()["data_freshness"] == "DEMO"
    assert len(ov.json()["indices"]) >= 3

    stks = client.get("/api/v1/stocks?exchange=NSE")
    assert stks.status_code == 200
    assert stks.json()["count"] > 10

    # 5. Candles & Indicators
    cnd = client.get("/api/v1/stocks/RELIANCE/candles?timeframe=1d&limit=120")
    assert cnd.status_code == 200
    assert cnd.json()["count"] > 50

    ind = client.get("/api/v1/stocks/RELIANCE/indicators")
    assert ind.status_code == 200
    assert "rsi_14" in ind.json()["indicators"]["momentum"]

    # 6. Prediction & Signal generation
    pred = client.get("/api/v1/predictions/RELIANCE?horizon=1d")
    assert pred.status_code == 200
    assert 0.0 < pred.json()["prob_up"] < 1.0

    sig = client.post("/api/v1/signals/generate/RELIANCE?horizon=1d")
    assert sig.status_code == 200
    assert sig.json()["classification"] in {
        "STRONG BULLISH", "BULLISH", "NEUTRAL", "BEARISH", "STRONG BEARISH"
    }

    # 7. Paper trading order + portfolio + risk settings
    ord_res = client.post(
        "/api/v1/paper-trading/orders",
        headers=headers,
        json={"symbol": "RELIANCE", "side": "BUY", "quantity": 10, "order_type": "MARKET"},
    )
    assert ord_res.status_code == 200
    assert ord_res.json()["status"] == "FILLED"

    pf = client.get("/api/v1/portfolio", headers=headers)
    assert pf.status_code == 200
    assert pf.json()["is_paper"] is True
    assert len(pf.json()["positions"]) == 1

    # 8. Backtest execution
    bt = client.post(
        "/api/v1/backtests/run",
        headers=headers,
        json={"symbol": "RELIANCE", "strategy_name": "technical", "initial_capital": 500000},
    )
    assert bt.status_code == 200
    assert bt.json()["strategy_name"] == "technical"

    # 9. News & Model performance & Risk analytics
    assert client.get("/api/v1/news").status_code == 200
    assert client.get("/api/v1/models/performance").status_code == 200
    assert client.get("/api/v1/risk/analytics", headers=headers).status_code == 200
