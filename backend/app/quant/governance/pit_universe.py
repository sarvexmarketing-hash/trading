"""Phase 13 Module 2: Point-in-Time Universe Integrity, NSE/BSE Corporate Actions & Survivorship Classification."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Exchange, HistoricalCandle, HistoricalConstituent, PointInTimeUniverseRecord, Stock


PIT_CLASSIFICATIONS = (
    "POINT_IN_TIME_VERIFIED",
    "PARTIALLY_VERIFIED",
    "SURVIVORSHIP_BIASED",
    "INCOMPLETE_HISTORY",
    "UNVERIFIED",
)


# Supplementary BSE & NSE historical corporate-event metadata anchored to real Indian exchange history
EXCHANGE_CORPORATE_METADATA: Dict[str, Dict[str, Any]] = {
    "ETERNAL": {
        "former_names": ["Zomato Ltd"],
        "former_symbols": ["ZOMATO"],
        "corporate_events": [
            {"date": "2021-07-23", "type": "IPO_LISTING", "detail": "Listed on NSE/BSE as ZOMATO"},
            {"date": "2025-03-20", "type": "RENAME", "detail": "Renamed ZOMATO -> ETERNAL"},
        ],
        "valid_from": "2021-07-23",
    },
    "KPITTECH": {
        "former_names": ["KPIT Engineering Ltd"],
        "former_symbols": [],
        "corporate_events": [
            {"date": "2019-04-22", "type": "DEMERGER_LISTING", "detail": "Demerged engineering arm listed independently after Birlasoft merger"},
        ],
        "valid_from": "2019-04-22",
    },
    "HAL": {
        "former_names": ["Hindustan Aeronautics Ltd"],
        "former_symbols": [],
        "corporate_events": [
            {"date": "2018-03-28", "type": "IPO_LISTING", "detail": "PSU defence IPO listing"},
            {"date": "2023-09-28", "type": "SPLIT", "detail": "2:1 equity face-value split (₹10 -> ₹5)"},
        ],
        "valid_from": "2018-04-02",
    },
    "DIXON": {
        "former_names": ["Dixon Technologies (India) Ltd"],
        "former_symbols": [],
        "corporate_events": [
            {"date": "2017-09-18", "type": "IPO_LISTING", "detail": "NSE/BSE IPO listing"},
            {"date": "2021-03-18", "type": "SPLIT", "detail": "5:1 equity split (₹10 -> ₹2)"},
        ],
        "valid_from": "2017-09-18",
    },
    "BSE": {
        "former_names": ["BSE Ltd"],
        "former_symbols": [],
        "corporate_events": [
            {"date": "2017-02-03", "type": "IPO_LISTING", "detail": "Listed strictly on NSE (self-listing restriction on BSE)"},
            {"date": "2022-03-21", "type": "BONUS", "detail": "2:1 bonus issue"},
            {"date": "2025-05-23", "type": "BONUS", "detail": "2:1 bonus issue"},
        ],
        "valid_from": "2017-02-03",
    },
    "HDFCBANK": {
        "former_names": ["HDFC Bank Ltd"],
        "former_symbols": ["HDFC (merged entity)"],
        "corporate_events": [
            {"date": "2023-07-13", "type": "MERGER", "detail": "Absorbed parent HDFC Ltd; pre-merger standalone HDFC.NS absent from Yahoo"},
        ],
        "valid_from": "1996-01-01",
    },
}


# Known BSE active/historical placeholder checks demonstrating explicit unverified status when uningested
BSE_REFERENCE_ENTRIES: List[Dict[str, Any]] = [
    {
        "exchange": "BSE",
        "symbol": "SENSEX_UNIVERSE",
        "company_name": "BSE SENSEX 30 Point-in-Time Roster",
        "historical_sector": "Multi-Sector Index",
        "listing_status": "ACTIVE",
        "data_status": "INCOMPLETE_HISTORY",
        "valid_from": "2023-09-04",
        "valid_to": None,
        "bars_present": 804,
        "expected_bars": 2467,
        "notes": "DB SENSEX index starts 2023-09-04 (804 bars vs 2467 NSE window); pre-2023 BSE constituent weights uningested.",
    },
    {
        "exchange": "BSE",
        "symbol": "BOM_EQUITY_FEED",
        "company_name": "BSE Cash Equities Historical OHLCV (.BO)",
        "historical_sector": "Broad Market",
        "listing_status": "ACTIVE",
        "data_status": "UNVERIFIED",
        "valid_from": None,
        "valid_to": None,
        "bars_present": 0,
        "expected_bars": 2467,
        "notes": "No historical BSE cash equity OHLCV series ingested in DB; explicitly marked UNVERIFIED (never synthesized).",
    },
]


def filter_pit_eligible_symbols(
    records: List[Dict[str, Any]],
    as_of_date: str,
) -> List[str]:
    """Return strictly eligible symbols on as_of_date respecting [valid_from, valid_to] & suspension blocks."""
    eligible: List[str] = []
    target_ts = pd.Timestamp(as_of_date)
    for rec in records:
        if rec.get("listing_status") == "SUSPENDED" or rec.get("data_status") == "UNVERIFIED":
            continue
        vf = rec.get("valid_from")
        vt = rec.get("valid_to")
        if vf and target_ts < pd.Timestamp(vf):
            continue
        if vt and target_ts > pd.Timestamp(vt):
            continue
        eligible.append(str(rec["symbol"]))
    return sorted(set(eligible))


def sync_and_score_pit_universe(db: Session, expected_window_bars: int = 2467) -> Dict[str, Any]:
    """Synchronize PIT NSE/BSE registry from DB + historical constituent probes without inventing missing data."""
    eq_rows = db.execute(
        select(Stock, Exchange.code)
        .join(Exchange, Stock.exchange_id == Exchange.id)
        .where(Stock.instrument_type == "EQUITY")
        .order_by(Exchange.code.asc(), Stock.symbol.asc())
    ).all()

    upserted: List[Dict[str, Any]] = []
    for stk, ex_code in eq_rows:
        agg = db.execute(
            select(
                func.count(HistoricalCandle.timestamp),
                func.min(HistoricalCandle.timestamp),
                func.max(HistoricalCandle.timestamp),
            ).where(HistoricalCandle.stock_id == stk.id, HistoricalCandle.timeframe == "1d")
        ).one()
        cnt = int(agg[0] or 0)
        mn_dt = agg[1].date().isoformat() if agg[1] else None
        mx_dt = agg[2].date().isoformat() if agg[2] else None
        meta = EXCHANGE_CORPORATE_METADATA.get(stk.symbol, {})
        comp_score = round(min(1.0, cnt / max(1, expected_window_bars)), 4)

        if cnt == 0:
            d_status = "UNVERIFIED"
        elif cnt < 2000:
            d_status = "INCOMPLETE_HISTORY"
        else:
            # Active 10y Yahoo equity series lacks full PIT index rebalance dates -> PARTIALLY_VERIFIED
            d_status = "PARTIALLY_VERIFIED"

        idx_hist = []
        if stk.index_membership:
            idx_hist.append(
                {
                    "index": stk.index_membership,
                    "from": meta.get("valid_from", mn_dt or "2016-12-19"),
                    "to": None,
                    "note": "Current membership observed in DB; quarterly historical rebalance snapshot unverified",
                }
            )

        rec_data = {
            "exchange": ex_code,
            "symbol": stk.symbol,
            "isin": stk.isin,
            "company_name": stk.name,
            "former_names": meta.get("former_names", []),
            "former_symbols": meta.get("former_symbols", []),
            "corporate_events": meta.get("corporate_events", []),
            "historical_index_membership": idx_hist,
            "historical_sector": stk.sector,
            "valid_from": meta.get("valid_from", mn_dt),
            "valid_to": None,
            "listing_status": "ACTIVE" if stk.is_active else "DELISTED",
            "data_status": d_status,
            "bars_present": cnt,
            "expected_bars": expected_window_bars,
            "completeness_score": comp_score,
            "corporate_action_adjusted": True if cnt > 0 else False,
            "notes": f"Yahoo delayed EOD OHLCV ({cnt} bars, {mn_dt}..{mx_dt}); split/dividend adjusted close stored." if cnt > 0 else "No 1d candles present.",
        }
        upserted.append(rec_data)

    # Merge Phase 12 historical delisted / merged / renamed / demerged NSE constituents
    hist_rows = db.execute(select(HistoricalConstituent)).scalars().all()
    seen_pairs = {(r["exchange"], r["symbol"]) for r in upserted}
    for hc in hist_rows:
        if ("NSE", hc.symbol) in seen_pairs:
            continue
        is_delisted_missing = hc.status in ("DELISTED", "MERGED") and not hc.vendor_data_available
        is_suspended_tail = hc.symbol in ("RCOM", "JETAIRWAYS") and hc.vendor_data_available
        if is_delisted_missing or not hc.vendor_data_available:
            d_status = "SURVIVORSHIP_BIASED" if hc.status in ("DELISTED", "MERGED") else "UNVERIFIED"
            l_status = hc.status
            score = 0.0
        elif is_suspended_tail:
            d_status = "INCOMPLETE_HISTORY"
            l_status = "SUSPENDED"
            score = round(min(1.0, (hc.bars_available or 0) / expected_window_bars) * 0.5, 4)
        else:
            d_status = "PARTIALLY_VERIFIED"
            l_status = hc.status
            score = round(min(1.0, (hc.bars_available or 0) / expected_window_bars), 4)

        upserted.append(
            {
                "exchange": "NSE",
                "symbol": hc.symbol,
                "isin": None,
                "company_name": hc.company_name,
                "former_names": [],
                "former_symbols": [hc.alias_or_successor] if hc.alias_or_successor else [],
                "corporate_events": [
                    {
                        "date": hc.effective_to or hc.effective_from,
                        "type": hc.status,
                        "detail": hc.notes or hc.status,
                    }
                ],
                "historical_index_membership": [{"index": hc.index_name, "from": hc.effective_from, "to": hc.effective_to}],
                "historical_sector": hc.sector,
                "valid_from": hc.effective_from,
                "valid_to": hc.effective_to,
                "listing_status": l_status,
                "data_status": d_status,
                "bars_present": int(hc.bars_available or 0),
                "expected_bars": expected_window_bars,
                "completeness_score": score,
                "corporate_action_adjusted": bool(hc.vendor_data_available),
                "notes": hc.notes,
            }
        )
        seen_pairs.add(("NSE", hc.symbol))

    for bref in BSE_REFERENCE_ENTRIES:
        if (bref["exchange"], bref["symbol"]) not in seen_pairs:
            upserted.append(
                {
                    **bref,
                    "isin": None,
                    "former_names": [],
                    "former_symbols": [],
                    "corporate_events": [],
                    "historical_index_membership": [],
                    "completeness_score": round(bref["bars_present"] / max(1, bref["expected_bars"]), 4),
                    "corporate_action_adjusted": False,
                }
            )
            seen_pairs.add((bref["exchange"], bref["symbol"]))

    # Persist into pit_universe_registry cleanly via upsert
    for item in upserted:
        existing = db.execute(
            select(PointInTimeUniverseRecord).where(
                PointInTimeUniverseRecord.exchange == item["exchange"],
                PointInTimeUniverseRecord.symbol == item["symbol"],
            )
        ).scalar_one_or_none()
        if existing is None:
            db.add(PointInTimeUniverseRecord(**item))
        else:
            for k, v in item.items():
                setattr(existing, k, v)
    db.commit()

    return summarize_pit_registry(upserted)


def summarize_pit_registry(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute honest dataset classification & completeness metrics (blocks POINT_IN_TIME_VERIFIED on any gap)."""
    total = len(records)
    if total == 0:
        return {
            "dataset_integrity_classification": "UNVERIFIED",
            "universe_completeness_score": 0.0,
            "total_securities_tracked": 0,
            "status_counts": {},
            "limitations": ["No point-in-time constituent records exist."],
        }

    status_counts: Dict[str, int] = {}
    for r in records:
        st = str(r["data_status"])
        status_counts[st] = status_counts.get(st, 0) + 1

    nse_records = [r for r in records if r["exchange"] == "NSE"]
    mean_completeness = round(sum(float(r["completeness_score"]) for r in nse_records) / max(1, len(nse_records)), 4)

    has_surv_bias = status_counts.get("SURVIVORSHIP_BIASED", 0) > 0
    has_unverified = status_counts.get("UNVERIFIED", 0) > 0
    has_incomplete = status_counts.get("INCOMPLETE_HISTORY", 0) > 0

    if has_surv_bias:
        overall_class = "SURVIVORSHIP_BIASED"
    elif has_unverified or has_incomplete:
        overall_class = "PARTIALLY_VERIFIED"
    elif all(r["data_status"] == "POINT_IN_TIME_VERIFIED" for r in records):
        overall_class = "POINT_IN_TIME_VERIFIED"
    else:
        overall_class = "PARTIALLY_VERIFIED"

    limitations = []
    if has_surv_bias:
        limitations.append(
            f"{status_counts['SURVIVORSHIP_BIASED']} delisted/merged historical NSE index members lack Yahoo historical OHLCV; backtests cannot claim POINT_IN_TIME_VERIFIED."
        )
    if has_incomplete:
        limitations.append(
            f"{status_counts['INCOMPLETE_HISTORY']} tracked securities have truncated IPO/suspension histories inside the 10-year window."
        )
    if status_counts.get("UNVERIFIED", 0) > 0:
        limitations.append(
            f"{status_counts['UNVERIFIED']} records (renamed/demerged legacy tickers and BSE cash feed) lack verified continuous history."
        )
    limitations.append("Quarterly historical NIFTY index rebalance snapshots require licensed NSE archive to upgrade from PARTIALLY_VERIFIED.")

    return {
        "dataset_integrity_classification": overall_class,
        "universe_completeness_score": mean_completeness,
        "total_securities_tracked": total,
        "nse_securities_tracked": len(nse_records),
        "status_counts": status_counts,
        "limitations": limitations,
    }
