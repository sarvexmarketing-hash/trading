"""Phase 14 Module 5: Point-in-Time Corporate Action Ledger & Dual Raw/Adjusted OHLCV Engine."""

from __future__ import annotations

from typing import Any, Dict, List
import pandas as pd
from sqlalchemy import asc, delete, select
from sqlalchemy.orm import Session

from app.db.models import (
    CorporateActionLedger,
    Exchange,
    HistoricalCandle,
    RawAdjustedBarStore,
    SecurityMaster,
    Stock,
)


CA_VERSION = "indian_ca_registry_v1"


# Genuine documented NSE corporate actions acrossSplits, Bonuses, Dividends, Rights, Mergers, Demergers, Symbol/ISIN changes
KNOWN_INDIAN_CORPORATE_ACTIONS: List[Dict[str, Any]] = [
    {"exchange": "NSE", "symbol": "HAL", "isin": "INE066F01020", "action_type": "SPLIT", "ex_date": "2023-09-28", "ratio_or_amount": "2:1 (₹10 -> ₹5)", "price_factor": 0.5, "vol_factor": 2.0, "source_already_adjusted": True},
    {"exchange": "NSE", "symbol": "DIXON", "isin": "INE935N01020", "action_type": "SPLIT", "ex_date": "2021-03-18", "ratio_or_amount": "5:1 (₹10 -> ₹2)", "price_factor": 0.2, "vol_factor": 5.0, "source_already_adjusted": True},
    {"exchange": "NSE", "symbol": "BSE", "isin": "INE118H01025", "action_type": "BONUS", "ex_date": "2022-03-21", "ratio_or_amount": "2:1 Bonus", "price_factor": 1.0 / 3.0, "vol_factor": 3.0, "source_already_adjusted": True},
    {"exchange": "NSE", "symbol": "BSE", "isin": "INE118H01025", "action_type": "BONUS", "ex_date": "2025-05-23", "ratio_or_amount": "2:1 Bonus", "price_factor": 1.0 / 3.0, "vol_factor": 3.0, "source_already_adjusted": True},
    {"exchange": "NSE", "symbol": "WIPRO", "isin": "INE075A01022", "action_type": "BONUS", "ex_date": "2024-12-03", "ratio_or_amount": "1:1 Bonus", "price_factor": 0.5, "vol_factor": 2.0, "source_already_adjusted": True},
    {"exchange": "NSE", "symbol": "RELIANCE", "isin": "INE002A01018", "action_type": "BONUS", "ex_date": "2024-10-28", "ratio_or_amount": "1:1 Bonus", "price_factor": 0.5, "vol_factor": 2.0, "source_already_adjusted": True},
    {"exchange": "NSE", "symbol": "INFY", "isin": "INE009A01021", "action_type": "DIVIDEND", "ex_date": "2024-05-31", "ratio_or_amount": "₹28/sh Final+Special", "price_factor": 0.980, "vol_factor": 1.0, "source_already_adjusted": True},
    {"exchange": "NSE", "symbol": "RELIANCE", "isin": "INE002A01018", "action_type": "RIGHTS", "ex_date": "2020-05-13", "ratio_or_amount": "1:15 Rights @ ₹1257", "price_factor": 0.988, "vol_factor": 1.0, "source_already_adjusted": True},
    {"exchange": "NSE", "symbol": "HDFCBANK", "isin": "INE040A01034", "action_type": "MERGER", "ex_date": "2023-07-13", "ratio_or_amount": "HDFC Ltd reverse merger (42:25)", "price_factor": 1.0, "vol_factor": 1.0, "source_already_adjusted": True},
    {"exchange": "NSE", "symbol": "TATAMOTORS", "isin": "INE155A01022", "action_type": "DEMERGER", "ex_date": "2025-10-01", "ratio_or_amount": "CV/PV corporate demerger & TMPV transition", "price_factor": 1.0, "vol_factor": 1.0, "source_already_adjusted": False},
    {"exchange": "NSE", "symbol": "ETERNAL", "isin": "INE758T01015", "action_type": "SYMBOL_CHANGE", "ex_date": "2025-03-20", "ratio_or_amount": "ZOMATO -> ETERNAL", "price_factor": 1.0, "vol_factor": 1.0, "source_already_adjusted": True},
    {"exchange": "NSE", "symbol": "MOTHERSON", "isin": "INE775A01035", "action_type": "ISIN_CHANGE", "ex_date": "2022-05-18", "ratio_or_amount": "MOTHERSUMI -> MOTHERSON restructuring", "price_factor": 1.0, "vol_factor": 1.0, "source_already_adjusted": True},
]


def apply_pit_corporate_action_adjustments(
    bars: List[Dict[str, Any]],
    actions: List[Dict[str, Any]],
    avoid_double_adjustment: bool = True,
) -> List[Dict[str, Any]]:
    """Compute dual raw + backward corporate-action adjusted OHLCV without double-adjusting."""
    if not bars:
        return []

    sorted_bars = sorted(bars, key=lambda b: str(b["bar_date"]))
    out: List[Dict[str, Any]] = []

    for bar in sorted_bars:
        b_dt = pd.Timestamp(str(bar["bar_date"]))
        p_factor = 1.0
        v_factor = 1.0
        skipped_pre_adjusted = False

        for act in actions:
            ex_dt = pd.Timestamp(str(act["ex_date"]))
            if b_dt < ex_dt:
                if avoid_double_adjustment and bool(act.get("source_already_adjusted", False)):
                    skipped_pre_adjusted = True
                    continue
                p_factor *= float(act.get("price_adjustment_factor", act.get("price_factor", 1.0)))
                v_factor *= float(act.get("volume_adjustment_factor", act.get("vol_factor", 1.0)))

        r_op = float(bar["open"])
        r_hi = float(bar["high"])
        r_lo = float(bar["low"])
        r_cl = float(bar["close"])
        r_vol = int(bar["volume"])

        out.append(
            {
                "bar_date": str(bar["bar_date"]),
                "raw_open": round(r_op, 4),
                "raw_high": round(r_hi, 4),
                "raw_low": round(r_lo, 4),
                "raw_close": round(r_cl, 4),
                "raw_volume": r_vol,
                "adj_open": round(r_op * p_factor, 4),
                "adj_high": round(r_hi * p_factor, 4),
                "adj_low": round(r_lo * p_factor, 4),
                "adj_close": round(r_cl * p_factor, 4),
                "adj_volume": int(round(r_vol * v_factor)),
                "cumulative_factor": round(p_factor, 6),
                "skipped_pre_adjusted": skipped_pre_adjusted,
            }
        )
    return out


def sync_corporate_actions_and_dual_bars(db: Session, max_bars_per_ca_symbol: int = 30) -> Dict[str, Any]:
    """Seed audited corporate actions ledger and store sample dual raw/adjusted bars for inspected CA symbols."""
    db.execute(delete(CorporateActionLedger))
    db.execute(delete(RawAdjustedBarStore))

    sec_map = {
        s.primary_symbol: s
        for s in db.execute(select(SecurityMaster).where(SecurityMaster.exchange == "NSE")).scalars().all()
    }

    for act in KNOWN_INDIAN_CORPORATE_ACTIONS:
        sm = sec_map.get(act["symbol"])
        db.add(
            CorporateActionLedger(
                security_id=sm.id if sm else None,
                exchange=act["exchange"],
                symbol=act["symbol"],
                isin=act["isin"] or (sm.isin if sm else None),
                action_type=act["action_type"],
                ex_date=act["ex_date"],
                ratio_or_amount=act["ratio_or_amount"],
                price_adjustment_factor=float(act["price_factor"]),
                volume_adjustment_factor=float(act["vol_factor"]),
                source_already_adjusted=bool(act["source_already_adjusted"]),
                source_ref="nse_bse_corporate_actions",
                verification_status="PARTIALLY_VERIFIED" if act["source_already_adjusted"] else "UNVERIFIED",
                notes=(
                    "Yahoo Finance historical OHLCV already split/bonus adjusted (raw unadjusted exchange Bhavcopy required for unadjusted series)."
                    if act["source_already_adjusted"]
                    else "Requires official NSE demerger adjustment & TMPV archive stitching."
                ),
            )
        )
    db.commit()

    # Store recent dual raw/adjusted bar ledger for CA symbols using anti-double-adjustment rule
    ca_syms = sorted({a["symbol"] for a in KNOWN_INDIAN_CORPORATE_ACTIONS})
    bars_stored = 0
    for sym in ca_syms:
        stk = db.execute(
            select(Stock).join(Exchange, Stock.exchange_id == Exchange.id).where(Exchange.code == "NSE", Stock.symbol == sym)
        ).scalar_one_or_none()
        if stk is None:
            continue
        candles = (
            db.execute(
                select(HistoricalCandle)
                .where(HistoricalCandle.stock_id == stk.id, HistoricalCandle.timeframe == "1d", HistoricalCandle.data_source == "yahoo_finance_delayed")
                .order_by(asc(HistoricalCandle.timestamp))
            )
            .scalars()
            .all()
        )[-max_bars_per_ca_symbol:]
        sym_actions = [a for a in KNOWN_INDIAN_CORPORATE_ACTIONS if a["symbol"] == sym]
        dual = apply_pit_corporate_action_adjustments(
            [
                {
                    "bar_date": c.timestamp.date().isoformat(),
                    "open": float(c.open),
                    "high": float(c.high),
                    "low": float(c.low),
                    "close": float(c.close),
                    "volume": int(c.volume),
                }
                for c in candles
            ],
            sym_actions,
            avoid_double_adjustment=True,
        )
        sm = sec_map.get(sym)
        for row in dual:
            db.add(
                RawAdjustedBarStore(
                    security_id=sm.id if sm else None,
                    exchange="NSE",
                    symbol=sym,
                    bar_date=row["bar_date"],
                    raw_open=row["raw_open"],
                    raw_high=row["raw_high"],
                    raw_low=row["raw_low"],
                    raw_close=row["raw_close"],
                    raw_volume=row["raw_volume"],
                    adj_open=row["adj_open"],
                    adj_high=row["adj_high"],
                    adj_low=row["adj_low"],
                    adj_close=row["adj_close"],
                    adj_volume=row["adj_volume"],
                    cumulative_factor=row["cumulative_factor"],
                    adjustment_version=CA_VERSION,
                    source_id="yahoo_finance_delayed",
                )
            )
            bars_stored += 1

    db.commit()
    return {"corporate_actions_count": len(KNOWN_INDIAN_CORPORATE_ACTIONS), "dual_bars_stored": bars_stored, "ca_version": CA_VERSION}
