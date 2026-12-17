"""Tests for Backtesting Engine, Transaction Charges, Walk-Forward OOS & Metrics."""

from datetime import datetime, timedelta
import pandas as pd

from app.backtesting.engine import BacktestConfig, IndianCostModel, run_backtest
from app.market_data.calendar import UTC
from app.market_data.providers.demo_provider import DemoMarketDataProvider


def test_indian_cost_model_calculations():
    cm = IndianCostModel()
    charges, slippage = cm.compute_charges(100_000.0, "BUY")
    # Brokerage (20) + Exch (3.25) + SEBI (0.10) + STT (100) + Stamp (15) + GST (~4.20)
    assert 135.0 <= charges <= 150.0
    assert slippage == 50.0  # 5 bps on 100k = 50 INR


def test_walk_forward_backtest_technical_and_xgboost():
    prov = DemoMarketDataProvider()
    end = datetime(2026, 12, 10, tzinfo=UTC)
    candles = prov.fetch_candles("TCS", "NSE", "1d", end - timedelta(days=500), end)
    df = pd.DataFrame([c.__dict__ for c in candles])

    tech_res = run_backtest(df, BacktestConfig(strategy_name="technical", initial_capital=500_000.0))
    assert tech_res["initial_capital"] == 500_000.0
    assert len(tech_res["equity_curve"]) > 50
    assert tech_res["max_drawdown_pct"] >= 0.0

    xgb_res = run_backtest(df, BacktestConfig(strategy_name="xgboost", initial_capital=500_000.0))
    assert xgb_res["final_capital"] > 0
    assert xgb_res["total_costs_inr"] >= 0.0
