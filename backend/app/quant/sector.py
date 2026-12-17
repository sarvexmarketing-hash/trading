"""Module 2: Sector Relative Strength, Breadth, Momentum & Rotation Analytics."""

from typing import Dict, List
import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.helpers import load_candles_df
from app.db.models import Exchange, Stock

TARGET_SECTORS = (
    "Banking",
    "IT",
    "Pharma",
    "Automobile",
    "Energy",
    "FMCG",
    "Metals",
    "Infrastructure",
    "Realty",
)

SECTOR_ALIASES = {
    "Information Technology": "IT",
    "Healthcare": "Pharma",
}


def normalize_sector(sec: str) -> str:
    return SECTOR_ALIASES.get(sec, sec)


def compute_sector_intelligence(db: Session, exchange: str = "NSE") -> Dict[str, object]:
    """Analyze sector relative strength vs NIFTY 50, breadth, volatility, leaders/laggards & rotation."""
    nifty_row = db.execute(
        select(Stock, Exchange)
        .join(Exchange, Stock.exchange_id == Exchange.id)
        .where(Stock.symbol == "NIFTY50", Exchange.code == exchange.upper())
        .limit(1)
    ).first()
    if nifty_row is None:
        return {"sectors": [], "outperformers": [], "market_breadth_pct": 50.0}

    nifty_df, freshness = load_candles_df(db, nifty_row[0], exchange.upper(), timeframe="1d", limit=260)
    if nifty_df.empty or len(nifty_df) < 65:
        return {"sectors": [], "outperformers": [], "market_breadth_pct": 50.0, "data_freshness": freshness.value}

    nifty_close = nifty_df.set_index("timestamp")["close"].astype(float)
    nifty_ret_5 = float((nifty_close.iloc[-1] / nifty_close.iloc[-6] - 1.0) * 100.0)
    nifty_ret_20 = float((nifty_close.iloc[-1] / nifty_close.iloc[-21] - 1.0) * 100.0)
    nifty_ret_60 = float((nifty_close.iloc[-1] / nifty_close.iloc[-61] - 1.0) * 100.0)

    eq_rows = db.execute(
        select(Stock, Exchange)
        .join(Exchange, Stock.exchange_id == Exchange.id)
        .where(
            Exchange.code == exchange.upper(),
            Stock.instrument_type == "EQUITY",
            Stock.is_active == True,  # noqa: E712
        )
    ).all()

    sector_buckets: Dict[str, List[dict]] = {s: [] for s in TARGET_SECTORS}
    all_above_sma20: List[bool] = []
    breadth_frames: List[pd.Series] = []

    for stk, exch in eq_rows:
        df, _ = load_candles_df(db, stk, exch.code, timeframe="1d", limit=260)
        if df.empty or len(df) < 65:
            continue

        s = df.set_index("timestamp")["close"].astype(float)
        sma20 = s.rolling(20).mean()
        sma50 = s.rolling(50).mean()
        above_20 = bool(s.iloc[-1] > sma20.iloc[-1])
        above_50 = bool(s.iloc[-1] > sma50.iloc[-1])
        all_above_sma20.append(above_20)
        breadth_frames.append((s > sma20).astype(float))

        ret_5 = float((s.iloc[-1] / s.iloc[-6] - 1.0) * 100.0)
        ret_20 = float((s.iloc[-1] / s.iloc[-21] - 1.0) * 100.0)
        ret_60 = float((s.iloc[-1] / s.iloc[-61] - 1.0) * 100.0)
        vol_20 = float(np.log(s / s.shift(1)).tail(20).std() * np.sqrt(252.0) * 100.0)

        sec_name = normalize_sector(stk.sector)
        item = {
            "symbol": stk.symbol,
            "name": stk.name,
            "sector": sec_name,
            "close": round(float(s.iloc[-1]), 2),
            "ret_5_pct": round(ret_5, 2),
            "ret_20_pct": round(ret_20, 2),
            "ret_60_pct": round(ret_60, 2),
            "rs_vs_nifty_20_pct": round(ret_20 - nifty_ret_20, 2),
            "vol_20_pct": round(vol_20, 2),
            "above_sma20": above_20,
            "above_sma50": above_50,
        }
        sector_buckets.setdefault(sec_name, []).append(item)

    market_breadth_pct = round(sum(1 for x in all_above_sma20 if x) / max(len(all_above_sma20), 1) * 100.0, 1)

    sectors_out: List[dict] = []
    outperformers: List[dict] = []

    for sec in TARGET_SECTORS:
        items = sector_buckets.get(sec, [])
        if not items:
            continue
        sec_ret_5 = float(np.mean([x["ret_5_pct"] for x in items]))
        sec_ret_20 = float(np.mean([x["ret_20_pct"] for x in items]))
        sec_ret_60 = float(np.mean([x["ret_60_pct"] for x in items]))
        sec_vol = float(np.mean([x["vol_20_pct"] for x in items]))
        sec_breadth = round(sum(1 for x in items if x["above_sma20"]) / len(items) * 100.0, 1)

        rs_20 = round(sec_ret_20 - nifty_ret_20, 2)
        rs_5 = round(sec_ret_5 - nifty_ret_5, 2)
        rs_60 = round(sec_ret_60 - nifty_ret_60, 2)
        # RS Momentum = short-term RS acceleration relative to 60d RS
        rs_momentum = round(rs_5 - (rs_60 / 4.0), 2)

        if rs_20 >= 0 and rs_momentum >= 0:
            rotation = "LEADING"
        elif rs_20 < 0 and rs_momentum >= 0:
            rotation = "IMPROVING"
        elif rs_20 >= 0 and rs_momentum < 0:
            rotation = "WEAKENING"
        else:
            rotation = "LAGGING"

        ranked = sorted(items, key=lambda x: x["rs_vs_nifty_20_pct"], reverse=True)
        for st in ranked:
            excess_sec = round(st["ret_20_pct"] - sec_ret_20, 2)
            st["excess_vs_sector_20_pct"] = excess_sec
            if st["rs_vs_nifty_20_pct"] > 0 and excess_sec >= 0:
                outperformers.append(st)

        sectors_out.append(
            {
                "sector": sec,
                "constituents": len(items),
                "momentum_5d_pct": round(sec_ret_5, 2),
                "momentum_20d_pct": round(sec_ret_20, 2),
                "momentum_60d_pct": round(sec_ret_60, 2),
                "rs_vs_nifty_20_pct": rs_20,
                "rs_momentum": rs_momentum,
                "rotation_quadrant": rotation,
                "sector_volatility_pct": round(sec_vol, 2),
                "sector_breadth_pct": sec_breadth,
                "leader": ranked[0],
                "laggard": ranked[-1],
                "stocks": ranked,
            }
        )

    sectors_out.sort(key=lambda x: x["rs_vs_nifty_20_pct"], reverse=True)
    outperformers.sort(key=lambda x: x["rs_vs_nifty_20_pct"], reverse=True)

    # Historical breadth time-series for Regime Detection
    breadth_ts = pd.Series(dtype=float)
    if breadth_frames:
        breadth_df = pd.concat(breadth_frames, axis=1)
        breadth_ts = (breadth_df.mean(axis=1) * 100.0).dropna()

    return {
        "benchmark": {
            "symbol": "NIFTY50",
            "ret_5_pct": round(nifty_ret_5, 2),
            "ret_20_pct": round(nifty_ret_20, 2),
            "ret_60_pct": round(nifty_ret_60, 2),
        },
        "data_freshness": freshness.value,
        "market_breadth_pct": market_breadth_pct,
        "sectors": sectors_out,
        "outperformers": outperformers[:12],
        "_breadth_series": breadth_ts,
    }
