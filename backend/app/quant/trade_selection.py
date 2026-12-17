"""Module 8: Advanced Utility-Based Trade Selection Engine."""

from typing import Dict, List
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.helpers import load_candles_df
from app.db.models import Exchange, Stock
from app.indicators.engine import compute_indicators
from app.market_data.base import DataFreshness
from app.quant.regime import detect_market_regimes, evaluate_regimes_historically
from app.quant.sector import compute_sector_intelligence, normalize_sector
from app.quant.volatility import forecast_volatility


def rank_trade_opportunities(
    db: Session,
    exchange: str = "NSE",
    round_trip_cost_pct: float = 0.28,
    limit: int = 20,
) -> Dict[str, object]:
    """Rank stocks by validated expected utility after risk, volatility & transaction costs."""
    sector_intel = compute_sector_intelligence(db, exchange=exchange)
    sector_map = {s["sector"]: s for s in sector_intel.get("sectors", [])}
    breadth_ts = sector_intel.get("_breadth_series")

    nifty_row = db.execute(
        select(Stock, Exchange)
        .join(Exchange, Stock.exchange_id == Exchange.id)
        .where(Stock.symbol == "NIFTY50", Exchange.code == exchange.upper())
        .limit(1)
    ).first()
    regime_state = {"primary_regime": "SIDEWAYS", "volatility_regime": "NORMAL_VOLATILITY", "structure_regime": "MEAN_REVERTING"}
    if nifty_row:
        ndf, _ = load_candles_df(db, nifty_row[0], exchange.upper(), timeframe="1d", limit=300)
        if not ndf.empty and len(ndf) >= 60:
            reg_df = detect_market_regimes(ndf, breadth_series=breadth_ts)
            eval_reg = evaluate_regimes_historically(reg_df)
            if eval_reg.get("current"):
                regime_state = eval_reg["current"]

    eq_rows = db.execute(
        select(Stock, Exchange)
        .join(Exchange, Stock.exchange_id == Exchange.id)
        .where(
            Exchange.code == exchange.upper(),
            Stock.instrument_type == "EQUITY",
            Stock.is_active == True,  # noqa: E712
        )
    ).all()

    candidates: List[dict] = []
    for stk, exch in eq_rows:
        df, freshness = load_candles_df(db, stk, exch.code, timeframe="1d", limit=260)
        if df.empty or len(df) < 65:
            continue

        ind = compute_indicators(df)
        vol_fc = forecast_volatility(df)
        last = ind.iloc[-1]
        close = float(last["close"])
        atr = float(vol_fc["atr_forecast"])
        garch_vol = float(vol_fc["garch_forecast_5d_pct"])
        rsi = float(last["rsi_14"]) if not np.isnan(last["rsi_14"]) else 50.0
        sma20 = float(last["sma_20"]) if not np.isnan(last["sma_20"]) else close
        sma50 = float(last["sma_50"]) if not np.isnan(last["sma_50"]) else close

        sec_name = normalize_sector(stk.sector)
        sec_info = sector_map.get(sec_name, {})
        sec_rs = float(sec_info.get("rs_vs_nifty_20_pct", 0.0))
        sec_rot = sec_info.get("rotation_quadrant", "NEUTRAL")

        # Structural expected 5d return estimate scaled by trend/RS/volatility (conservative)
        trend_score = ((close - sma20) / sma20) * 100.0 * 0.35 + ((sma20 - sma50) / sma50) * 100.0 * 0.25
        rsi_penalty = -0.35 * max(0.0, rsi - 72.0) / 10.0  # penalize chasing overbought
        rs_bonus = np.clip(sec_rs * 0.08, -0.4, 0.6)
        raw_expected_5d_pct = round(float(np.clip(trend_score + rs_bonus + rsi_penalty, -3.5, 3.5)), 2)

        # Risk & Cost adjustments
        stop_dist = max(atr * 2.0, close * 0.015)
        target_dist = max(atr * 3.2, close * 0.025)
        rr_ratio = round(target_dist / stop_dist, 2)
        vol_penalty_pct = round(max(0.0, (garch_vol - 18.0) * 0.03), 2)
        regime_bonus = 0.25 if (regime_state["primary_regime"] == "STRONG_BULLISH" and raw_expected_5d_pct > 0) else (
            -0.35 if regime_state["primary_regime"] == "STRONG_BEARISH" and raw_expected_5d_pct > 0 else 0.0
        )

        # Reliability check: STALE or UNAVAILABLE data forces NO_TRADE
        reliable = freshness not in (DataFreshness.STALE, DataFreshness.UNAVAILABLE)
        net_utility_score = round(
            raw_expected_5d_pct - round_trip_cost_pct - vol_penalty_pct + regime_bonus,
            2,
        )

        if not reliable:
            decision = "NO_TRADE"
            reason = f"Blocked: data freshness is {freshness.value}."
        elif net_utility_score <= 0.15 or rr_ratio < 1.5:
            decision = "NO_TRADE"
            reason = "Insufficient post-cost risk-adjusted utility."
        else:
            decision = "QUALIFIED_LONG"
            reason = f"Positive utility net of {round_trip_cost_pct:.2f}% costs & {garch_vol:.1f}% GARCH vol."

        candidates.append(
            {
                "symbol": stk.symbol,
                "sector": sec_name,
                "sector_rotation": sec_rot,
                "sector_rs_20_pct": sec_rs,
                "close": round(close, 2),
                "expected_5d_return_pct": raw_expected_5d_pct,
                "garch_5d_vol_pct": garch_vol,
                "transaction_cost_pct": round_trip_cost_pct,
                "risk_reward_ratio": rr_ratio,
                "net_utility_score": net_utility_score,
                "decision": decision,
                "reason": reason,
                "data_freshness": freshness.value,
            }
        )

    candidates.sort(key=lambda x: (x["decision"] == "QUALIFIED_LONG", x["net_utility_score"]), reverse=True)
    return {
        "market_regime": regime_state,
        "qualified_count": sum(1 for c in candidates if c["decision"] == "QUALIFIED_LONG"),
        "no_trade_count": sum(1 for c in candidates if c["decision"] == "NO_TRADE"),
        "opportunities": candidates[:limit],
    }
