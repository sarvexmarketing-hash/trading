"""Phase 11 Quantitative Strategy Research, Cost Attribution & Validation Tests."""

from datetime import datetime, timedelta

from app.db.models import StrategyResearchRun
from app.market_data.base import DataFreshness
from app.market_data.calendar import UTC
from app.market_data.providers.demo_provider import DemoMarketDataProvider
from app.market_data.universe import get_instrument_spec
from app.quant.research.costs import (
    IndianSegmentCostConfig,
    compute_cost_attribution_matrix,
    compute_leg_cost_breakdown,
    resolve_cap_tier,
)
from app.quant.research.strategies import (
    STRATEGY_SPECS,
    prepare_symbol_research_frame,
    simulate_research_strategy,
)
from app.quant.research.validation import bootstrap_expectancy_ci, classify_strategy_selection
import pandas as pd


def test_indian_cost_attribution_and_breakeven_matrix():
    deliv = IndianSegmentCostConfig.delivery_standard()
    intra = IndianSegmentCostConfig.intraday_mis()

    b_del = compute_leg_cost_breakdown(100_000.0, "BUY", deliv, cap_tier="NIFTY 50")
    s_del = compute_leg_cost_breakdown(100_000.0, "SELL", deliv, cap_tier="NIFTY 50")
    b_int = compute_leg_cost_breakdown(100_000.0, "BUY", intra, cap_tier="NIFTY 50")

    # Delivery STT applies on BUY and SELL (0.1%), intraday STT 0 on BUY
    assert b_del["stt_inr"] == 100.0
    assert s_del["stt_inr"] == 100.0
    assert s_del["dp_charge_inr"] > 0
    assert b_int["stt_inr"] == 0.0
    assert b_del["total_friction_bps"] > b_int["total_friction_bps"]

    # Small-cap slippage must exceed NIFTY 50 large-cap slippage
    b_mid = compute_leg_cost_breakdown(100_000.0, "BUY", deliv, cap_tier="NIFTY MIDCAP")
    b_sml = compute_leg_cost_breakdown(100_000.0, "BUY", deliv, cap_tier="SMALLCAP LIQUID")
    assert b_sml["slippage_bps"] > b_mid["slippage_bps"] > b_del["slippage_bps"]

    matrix = compute_cost_attribution_matrix(notional_inr=150_000.0)
    assert len(matrix["matrix"]) == 12
    row0 = matrix["matrix"][0]
    assert row0["holding_breakeven"]["1d"]["required_daily_edge_bps"] > row0["holding_breakeven"]["20d"]["required_daily_edge_bps"]


def test_bootstrap_ci_and_selection_gates():
    low, high, p = bootstrap_expectancy_ci([1.5, 2.0, -0.5, 1.8, 2.2, 1.1, 0.9, 1.4] * 4)
    assert low > 0.0
    assert high > low
    assert p < 0.05

    status_good, _ = classify_strategy_selection(
        {
            "sample_size": 40,
            "net_return_pct": 18.5,
            "sharpe_ratio": 1.15,
            "max_drawdown_pct": 9.2,
            "profit_factor": 1.65,
            "bootstrap_p_value": 0.02,
            "expectancy_per_trade_pct": 0.95,
            "fold_stability": [{"net_pnl_inr": 40000}, {"net_pnl_inr": 50000}, {"net_pnl_inr": -5000}],
            "sector_breakdown": {"IT": {}, "Banking": {}, "Metals": {}},
        },
        benchmark_return_pct=12.0,
    )
    assert status_good == "PAPER_CANDIDATE"

    status_bad, _ = classify_strategy_selection(
        {
            "sample_size": 30,
            "net_return_pct": -8.5,
            "sharpe_ratio": -1.2,
            "max_drawdown_pct": 14.0,
            "profit_factor": 0.55,
            "bootstrap_p_value": 0.98,
            "expectancy_per_trade_pct": -0.6,
            "fold_stability": [],
            "sector_breakdown": {"IT": {}},
        },
        benchmark_return_pct=12.0,
    )
    assert status_bad == "DISABLED"


def test_research_strategy_accounting_and_all_8_specs():
    assert len(STRATEGY_SPECS) == 8
    assert resolve_cap_tier("NIFTY MIDCAP 100") == "NIFTY MIDCAP"

    prov = DemoMarketDataProvider()
    end = datetime.now(UTC)
    start = end - timedelta(days=500)
    frames = {}
    nifty_map = {}
    for sym in ("NIFTY50", "RELIANCE", "TCS", "ICICIBANK"):
        candles = prov.fetch_candles(sym, "NSE", "1d", start, end)
        df = pd.DataFrame(
            [
                {
                    "timestamp": c.timestamp,
                    "open": c.open,
                    "high": c.high,
                    "low": c.low,
                    "close": c.close,
                    "volume": max(100_000, c.volume),
                }
                for c in candles
            ]
        )
        if sym == "NIFTY50":
            nifty_map = dict(zip(df["timestamp"], df["close"]))
        else:
            spec = get_instrument_spec(sym, "NSE")
            ind_df = prepare_symbol_research_frame(df, nifty_map)
            frames[sym] = (spec.sector if spec else "General", "NIFTY 50", "NIFTY 50", ind_df)

    all_dates = sorted({d for _, _, _, df in frames.values() for d in df["timestamp"].tolist()})
    summary, trades = simulate_research_strategy(
        "trend_following",
        frames,
        start_date=all_dates[210],
        end_date=all_dates[-1],
        holding_days=10,
        exit_mode="PARTIAL_BOOKING",
    )
    assert summary["strategy_name"] == "trend_following"
    for t in trades:
        # Strict accounting identity check: gross - brok - stat - slip == net
        calc_net = round(
            t["gross_pnl_inr"] - t["brokerage_inr"] - t["statutory_charges_inr"] - t["slippage_inr"], 2
        )
        assert abs(calc_net - t["net_pnl_inr"]) <= 0.15


def test_phase11_research_api_endpoints(client, db_session):
    run = StrategyResearchRun(
        experiment_group="CORE_8_STRATEGIES_OOS",
        strategy_name="trend_following",
        category="Trend Following",
        horizon_days=15,
        exit_mode="ATR_TRAILING",
        period_start="2023-01-01",
        period_end="2026-12-11",
        selection_status="RESEARCH_CANDIDATE",
        sample_size=12,
        total_signals=30,
        net_return_pct=4.5,
        sharpe_ratio=0.72,
    )
    db_session.add(run)
    db_session.commit()

    s_res = client.get("/api/v1/quant/research/summary")
    assert s_res.status_code == 200
    assert s_res.json()["total_persisted_runs"] >= 1

    d_res = client.get(f"/api/v1/quant/research/runs/{run.id}")
    assert d_res.status_code == 200
    assert d_res.json()["strategy_name"] == "trend_following"

    c_res = client.get("/api/v1/quant/research/cost-matrix")
    assert c_res.status_code == 200
    assert len(c_res.json()["matrix"]) == 12
