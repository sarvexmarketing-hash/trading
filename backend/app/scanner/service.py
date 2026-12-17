"""Market-Wide NSE Stock Scanner across Momentum, Volume, Breakouts, Reversals, Volatility & Crossovers."""

from typing import Dict, List, Optional

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.helpers import load_candles_df
from app.db.models import Exchange, Stock
from app.indicators.engine import compute_indicators

SCANNER_CATEGORIES = (
    "STRONG_BULLISH_MOMENTUM",
    "STRONG_BEARISH_MOMENTUM",
    "UNUSUAL_VOLUME",
    "BREAKOUT_CANDIDATE",
    "BREAKDOWN_CANDIDATE",
    "TREND_REVERSAL",
    "HIGH_VOLATILITY",
    "LOW_VOLATILITY",
    "MA_CROSSOVER",
)


def scan_nse_universe(
    db: Session,
    category: Optional[str] = None,
    sector: Optional[str] = None,
    exchange: str = "NSE",
    limit: int = 50,
) -> Dict[str, object]:
    stmt = (
        select(Stock, Exchange)
        .join(Exchange, Stock.exchange_id == Exchange.id)
        .where(
            Exchange.code == exchange.upper(),
            Stock.instrument_type == "EQUITY",
            Stock.is_active == True,  # noqa: E712
        )
    )
    if sector:
        stmt = stmt.where(Stock.sector.ilike(f"%{sector}%"))

    rows = db.execute(stmt.order_by(Stock.symbol.asc())).all()
    results: List[dict] = []
    category_counts: Dict[str, int] = {cat: 0 for cat in SCANNER_CATEGORIES}

    for stk, exch in rows:
        df, freshness = load_candles_df(db, stk, exch.code, timeframe="1d", limit=250)
        if df.empty or len(df) < 55:
            continue

        ind = compute_indicators(df)
        last = ind.iloc[-1]
        prev = ind.iloc[-2]
        close = float(last["close"])
        prev_close = float(prev["close"])
        chg_pct = ((close - prev_close) / prev_close) * 100.0 if prev_close else 0.0

        ema9 = _safe(last.get("ema_9"))
        ema20 = _safe(last.get("ema_20"))
        sma20 = _safe(last.get("sma_20"))
        sma50 = _safe(last.get("sma_50"))
        rsi = _safe(last.get("rsi_14")) or 50.0
        macd_hist = _safe(last.get("macd_hist")) or 0.0
        roc10 = _safe(last.get("roc_10")) or 0.0
        rel_vol = _safe(last.get("relative_volume")) or 1.0
        hv20 = _safe(last.get("hist_volatility_20")) or 22.0
        trend_str = _safe(last.get("trend_strength")) or 20.0
        breakout_up = int(last.get("breakout_up", 0) or 0)
        breakout_dn = int(last.get("breakout_down", 0) or 0)
        ema_cross = int(last.get("ema_9_20_cross", 0) or 0)
        sma_cross = int(last.get("sma_20_50_cross", 0) or 0)
        div = int(last.get("momentum_divergence", 0) or 0)
        res_lvl = _safe(last.get("resistance_level")) or close
        sup_lvl = _safe(last.get("support_level")) or close

        tags: List[str] = []
        if ema20 and sma50 and close > ema20 > sma50 and rsi >= 54 and macd_hist > 0 and roc10 > 0:
            tags.append("STRONG_BULLISH_MOMENTUM")
        if ema20 and sma50 and close < ema20 < sma50 and rsi <= 46 and macd_hist < 0 and roc10 < 0:
            tags.append("STRONG_BEARISH_MOMENTUM")
        if rel_vol >= 1.75:
            tags.append("UNUSUAL_VOLUME")
        if breakout_up == 1 or (res_lvl > 0 and (res_lvl - close) / res_lvl <= 0.01 and rel_vol >= 1.2):
            tags.append("BREAKOUT_CANDIDATE")
        if breakout_dn == 1 or (sup_lvl > 0 and (close - sup_lvl) / sup_lvl <= 0.01 and rel_vol >= 1.2):
            tags.append("BREAKDOWN_CANDIDATE")
        if div != 0 or (rsi <= 32 and chg_pct > 0.5) or (rsi >= 72 and chg_pct < -0.5):
            tags.append("TREND_REVERSAL")
        if hv20 >= 30.0:
            tags.append("HIGH_VOLATILITY")
        if hv20 <= 16.0:
            tags.append("LOW_VOLATILITY")
        if ema_cross != 0 or sma_cross != 0:
            tags.append("MA_CROSSOVER")

        for t in tags:
            category_counts[t] = category_counts.get(t, 0) + 1

        # Validated feature ranking score (signed: + bullish momentum, - bearish momentum; magnitude = conviction)
        trend_comp = 0.0
        if ema20 and sma50:
            trend_comp = ((close - sma50) / sma50) * 100.0
        mom_comp = ((rsi - 50.0) / 10.0) + np.clip(roc10 / 2.5, -4.0, 4.0)
        vol_boost = min(2.0, max(0.0, rel_vol - 1.0)) * (1.0 if chg_pct >= 0 else -1.0)
        cross_bonus = (1.5 * ema_cross) + (2.0 * sma_cross) + (1.5 * breakout_up) - (1.5 * breakout_dn)
        composite_score = round(float(trend_comp + mom_comp + vol_boost + cross_bonus), 2)

        if category and category != "ALL" and category not in tags:
            continue

        results.append(
            {
                "symbol": stk.symbol,
                "name": stk.name,
                "exchange": exch.code,
                "sector": stk.sector,
                "close": round(close, 2),
                "change_pct": round(chg_pct, 2),
                "rsi_14": round(rsi, 1),
                "roc_10": round(roc10, 2),
                "relative_volume": round(rel_vol, 2),
                "hist_volatility_20": round(hv20, 1),
                "trend_strength": round(trend_str, 1),
                "sma_20": round(sma20, 2) if sma20 else None,
                "sma_50": round(sma50, 2) if sma50 else None,
                "composite_score": composite_score,
                "tags": tags,
                "data_freshness": freshness.value,
                "data_source": str(last.get("data_source", "unknown")),
                "as_of": last["timestamp"].isoformat() if hasattr(last["timestamp"], "isoformat") else str(last["timestamp"]),
            }
        )

    results.sort(key=lambda x: abs(x["composite_score"]), reverse=True)
    return {
        "exchange": exchange.upper(),
        "scanned_count": len(rows),
        "matched_count": len(results),
        "category_counts": category_counts,
        "items": results[:limit],
    }


def _safe(val) -> Optional[float]:
    if val is None or (isinstance(val, float) and (np.isnan(val) or np.isinf(val))):
        return None
    try:
        f = float(val)
        return None if (np.isnan(f) or np.isinf(f)) else f
    except Exception:
        return None
