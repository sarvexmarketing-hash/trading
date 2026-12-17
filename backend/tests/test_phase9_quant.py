"""Phase 9 Tests: Regime HMM, Sector Intelligence, Advanced Features, Volatility, News PIT, Options, Dynamic Ensemble & Experiments."""

from datetime import datetime, timedelta
import pandas as pd

from app.db.models import NewsArticle, SentimentScore, Stock
from app.indicators.features import ADVANCED_FEATURE_COLUMNS, build_advanced_feature_matrix
from app.market_data.calendar import UTC
from app.market_data.providers.demo_provider import DemoMarketDataProvider
from app.ml.dynamic_ensemble import DynamicRegimeEnsemble
from app.news.service import classify_news_event, get_point_in_time_sentiment
from app.quant.experiments import run_phase9_experiment
from app.quant.options import analyze_options_chain
from app.quant.regime import detect_market_regimes, evaluate_regimes_historically
from app.quant.volatility import forecast_volatility


def _make_df(symbol="RELIANCE", days=450):
    prov = DemoMarketDataProvider()
    end = datetime(2026, 12, 10, tzinfo=UTC)
    candles = prov.fetch_candles(symbol, "NSE", "1d", end - timedelta(days=days), end)
    return pd.DataFrame([c.__dict__ for c in candles])


def test_regime_detection_and_volatility_forecasting():
    mkt_df = _make_df("NIFTY50", 450)
    reg_df = detect_market_regimes(mkt_df)
    assert not reg_df.empty
    assert set(reg_df["primary_regime"]).issubset({"STRONG_BULLISH", "STRONG_BEARISH", "SIDEWAYS"})
    assert set(reg_df["volatility_regime"]).issubset({"HIGH_VOLATILITY", "LOW_VOLATILITY", "NORMAL_VOLATILITY"})
    assert set(reg_df["structure_regime"]).issubset({"TRENDING", "MEAN_REVERTING"})

    hist = evaluate_regimes_historically(reg_df)
    assert len(hist["historical_evaluation"]) >= 3

    vol_fc = forecast_volatility(_make_df("RELIANCE", 300))
    assert vol_fc["garch_forecast_1d_pct"] > 0
    assert vol_fc["ewma_vol_pct"] > 0
    assert len(vol_fc["predicted_ranges"]) == 3


def test_advanced_features_causal_invariance():
    stk_df = _make_df("TCS", 450)
    mkt_df = _make_df("NIFTY50", 450)
    X_full, _, _ = build_advanced_feature_matrix(stk_df, market_df=mkt_df, include_targets=False)
    cut = len(stk_df) - 15
    X_pref, _, _ = build_advanced_feature_matrix(stk_df.iloc[:cut].copy(), market_df=mkt_df.iloc[:cut].copy(), include_targets=False)

    assert len(ADVANCED_FEATURE_COLUMNS) == 51
    # Verify features at the final prefix bar match (except HMM fit window ratio which depends on series length; verify strictly causal technical/RS/vol cols)
    for col in ("ret_2", "ret_60", "vol_ratio_5_20", "rs_vs_nifty_20", "corr_nifty_20", "hurst_proxy_20", "overnight_gap_pct"):
        assert abs(float(X_pref.iloc[-1][col]) - float(X_full[X_full["timestamp"] == X_pref.iloc[-1]["timestamp"]].iloc[0][col])) < 1e-6


def test_point_in_time_news_and_options_no_fabrication(db_session):
    evt = classify_news_event("RELIANCE announces Q3 quarterly profit beat and dividend")
    assert evt["is_earnings_event"] is True
    assert evt["is_corporate_announcement"] is True

    # Future news article must NOT leak into earlier prediction timestamp
    stk = db_session.query(Stock).filter(Stock.symbol == "TCS").first()
    now = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
    future_art = NewsArticle(
        title="Future earnings surprise",
        summary="Future leak test",
        source="Test",
        url="test://future_pit_check",
        published_at=now + timedelta(days=2),
        category="earnings",
        primary_stock_id=stk.id,
        data_label="DEMO",
    )
    db_session.add(future_art)
    db_session.flush()
    db_session.add(
        SentimentScore(
            article_id=future_art.id,
            stock_id=stk.id,
            model_name="test",
            label="positive",
            positive_prob=0.9,
            negative_prob=0.05,
            neutral_prob=0.05,
            net_score=0.85,
            impact_score=0.9,
        )
    )
    db_session.commit()

    pit = get_point_in_time_sentiment(db_session, stk.id, as_of=now)
    assert pit["article_count"] == 0  # Future article excluded!

    # Options module disabled when no authorized feed
    disabled_opt = analyze_options_chain("NIFTY50", chain_contracts=None)
    assert disabled_opt["enabled"] is False
    assert disabled_opt["pcr_oi"] is None

    # Active when authorized chain provided
    active_opt = analyze_options_chain(
        "NIFTY50",
        chain_contracts=[
            {"option_type": "CE", "open_interest": 100000, "change_in_oi": 5000, "volume": 20000, "implied_volatility": 14.2},
            {"option_type": "PE", "open_interest": 120000, "change_in_oi": 15000, "volume": 25000, "implied_volatility": 15.0},
        ],
        spot_price=24500.0,
        futures_price=24560.0,
    )
    assert active_opt["enabled"] is True
    assert active_opt["pcr_oi"] == 1.2
    assert active_opt["futures_basis_pct"] > 0


def test_dynamic_ensemble_no_trade_and_quant_apis(client, db_session):
    import numpy as np

    dyn = DynamicRegimeEnsemble(min_val_acc=0.60)  # high floor to test model disabling -> NO_TRADE
    y_dir = np.array([0, 1] * 25)
    y_ret = np.where(y_dir == 1, 0.01, -0.01)
    # Failing model predicts constant 0 -> 50% acc < 60% floor
    bad_p = np.full(50, 0.45)
    bad_r = np.zeros(50)
    dyn.fit(
        val_preds={"bad_model": (bad_p, bad_r)},
        base_prob=np.full(50, 0.5),
        base_ret=np.zeros(50),
        y_dir_val=y_dir,
        y_ret_val=y_ret,
        val_regimes=["SIDEWAYS"] * 50,
    )
    dec = dyn.predict({"bad_model": (0.7, 0.02)}, regime="SIDEWAYS")
    assert dec.decision == "NO_TRADE"

    # Quant API routes
    assert client.get("/api/v1/quant/regimes?symbol=NIFTY50").status_code == 200
    assert client.get("/api/v1/quant/sectors").status_code == 200
    assert client.get("/api/v1/quant/volatility/RELIANCE").status_code == 200
    opt = client.get("/api/v1/quant/options/RELIANCE")
    assert opt.status_code == 200 and opt.json()["enabled"] is False
    assert client.get("/api/v1/quant/opportunities").status_code == 200

    exp = client.post("/api/v1/quant/experiments/run", json={"symbol": "RELIANCE", "horizon": "1d", "horizon_bars": 1})
    assert exp.status_code == 200
    assert "delta_vs_phase8" in exp.json()
