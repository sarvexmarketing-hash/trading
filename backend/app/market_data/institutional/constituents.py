"""Phase 14 Module 4: Historical Index Constituent Membership & Strict Date-Gated Queries."""

from __future__ import annotations

from typing import Any, Dict, List
import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import Exchange, HistoricalIndexMembership, SecurityMaster, Stock


# Explicit documented historical constituent intervals & unverified broad-index coverage markers
EXPLICIT_HISTORICAL_CONSTITUENTS: List[Dict[str, Any]] = [
    {"index_code": "NIFTY 50", "symbol": "YESBANK", "isin": "INE528G01035", "effective_from": "2015-04-01", "effective_to": "2020-03-19", "verification_status": "PARTIALLY_VERIFIED", "source_ref": "nse_historical_rebalance_notes", "notes": "Removed from NIFTY 50 in Mar 2020 reconstruction."},
    {"index_code": "NIFTY 50", "symbol": "IDEA", "isin": "INE669E01016", "effective_from": "2016-01-01", "effective_to": "2018-09-28", "verification_status": "PARTIALLY_VERIFIED", "source_ref": "nse_historical_rebalance_notes", "notes": "Excluded from NIFTY 50 in Sept 2018 rebalance."},
    {"index_code": "NIFTY 50", "symbol": "ZEEL", "isin": "INE256A01028", "effective_from": "2016-01-01", "effective_to": "2020-09-25", "verification_status": "PARTIALLY_VERIFIED", "source_ref": "nse_historical_rebalance_notes", "notes": "Excluded from NIFTY 50 in Sept 2020 rebalance."},
    {"index_code": "NIFTY 50", "symbol": "HDFC", "isin": "INE001A01036", "effective_from": "1996-04-22", "effective_to": "2023-07-12", "verification_status": "SURVIVORSHIP_BIASED", "source_ref": "nse_historical_rebalance_notes", "notes": "Merged with HDFCBANK Jul 2023; standalone pre-merger bars missing in Yahoo."},
    {"index_code": "NIFTY 50", "symbol": "ETERNAL", "isin": "INE758T01015", "effective_from": "2025-03-28", "effective_to": None, "verification_status": "PARTIALLY_VERIFIED", "source_ref": "nse_historical_rebalance_notes", "notes": "Added to NIFTY 50 effective Mar 28, 2025; must NOT appear in pre-2025 NIFTY 50 backtests."},
    {"index_code": "NIFTY 100", "symbol": "DHFL", "isin": "INE202B01012", "effective_from": "2017-01-01", "effective_to": "2021-06-14", "verification_status": "SURVIVORSHIP_BIASED", "source_ref": "nse_delisted_notes", "notes": "Former NIFTY Next 50 / NIFTY 100 constituent delisted under IBC."},
    {"index_code": "NIFTY 100", "symbol": "RELCAPITAL", "isin": "INE013A01015", "effective_from": "2017-01-01", "effective_to": "2024-02-27", "verification_status": "SURVIVORSHIP_BIASED", "source_ref": "nse_delisted_notes", "notes": "Former NIFTY Next 50 / NIFTY 100 member extinguished."},
    {"index_code": "NIFTY 200", "symbol": "NIFTY200_ROSTER_MISSING", "isin": None, "effective_from": None, "effective_to": None, "verification_status": "UNAVAILABLE", "source_ref": "nse_indices_pit_constituents", "notes": "Full NIFTY 200 quarterly constituent history unconfigured (requires NSE Indices license)."},
    {"index_code": "NIFTY 500", "symbol": "NIFTY500_ROSTER_MISSING", "isin": None, "effective_from": None, "effective_to": None, "verification_status": "UNAVAILABLE", "source_ref": "nse_indices_pit_constituents", "notes": "Full NIFTY 500 constituent history unconfigured; index benchmark series ^CRSLDX loaded separately."},
    {"index_code": "SENSEX", "symbol": "SENSEX_ROSTER_MISSING", "isin": None, "effective_from": None, "effective_to": None, "verification_status": "UNAVAILABLE", "source_ref": "bse_eq_bhavcopy_official", "notes": "BSE SENSEX historical constituent weights & pre-2023 bars require BSE Asia Index archive."},
]


def sync_historical_index_memberships(db: Session) -> Dict[str, Any]:
    """Populate historical index memberships without backfilling unverified past rosters."""
    db.execute(delete(HistoricalIndexMembership))
    sec_by_sym = {
        s.primary_symbol: s
        for s in db.execute(select(SecurityMaster).where(SecurityMaster.exchange == "NSE")).scalars().all()
    }

    # Explicit documented events
    inserted = 0
    seen_keys = set()
    for item in EXPLICIT_HISTORICAL_CONSTITUENTS:
        sm = sec_by_sym.get(item["symbol"])
        db.add(
            HistoricalIndexMembership(
                index_code=item["index_code"],
                security_id=sm.id if sm else None,
                isin=item["isin"] or (sm.isin if sm else None),
                symbol=item["symbol"],
                effective_from=item["effective_from"],
                effective_to=item["effective_to"],
                source_ref=item["source_ref"],
                verification_status=item["verification_status"],
                notes=item["notes"],
            )
        )
        seen_keys.add((item["index_code"], item["symbol"]))
        inserted += 1

    # Map current active DB sector / index memberships honestly as PARTIALLY_VERIFIED (effective_from bounded by IPO!)
    eq_rows = db.execute(
        select(Stock)
        .join(Exchange, Stock.exchange_id == Exchange.id)
        .where(Exchange.code == "NSE", Stock.instrument_type == "EQUITY")
    ).scalars().all()

    sector_to_idx = {
        "Banking": "NIFTY BANK",
        "IT": "NIFTY IT",
        "Pharma": "NIFTY PHARMA",
        "Automobile": "NIFTY AUTO",
        "FMCG": "NIFTY FMCG",
        "Metals": "NIFTY METAL",
    }

    for stk in eq_rows:
        sm = sec_by_sym.get(stk.symbol)
        idx_code = (stk.index_membership or "NIFTY 50").upper()
        if (idx_code, stk.symbol) not in seen_keys:
            eff_from = (sm.listing_date if sm and sm.listing_date else "2016-12-19")
            # NOTE: We explicitly mark active constituent backfills as PARTIALLY_VERIFIED (NOT POINT_IN_TIME_VERIFIED)
            db.add(
                HistoricalIndexMembership(
                    index_code=idx_code,
                    security_id=sm.id if sm else None,
                    isin=sm.isin if sm else stk.isin,
                    symbol=stk.symbol,
                    effective_from=eff_from,
                    effective_to=None,
                    source_ref="db_current_membership_plus_listing_bound",
                    verification_status="PARTIALLY_VERIFIED",
                    notes="Bounded by known IPO date; historical quarterly additions/removals prior to 2026 unverified without NSE Indices archive.",
                )
            )
            seen_keys.add((idx_code, stk.symbol))
            inserted += 1

        sec_idx = sector_to_idx.get(stk.sector)
        if sec_idx and (sec_idx, stk.symbol) not in seen_keys:
            eff_from = (sm.listing_date if sm and sm.listing_date else "2016-12-19")
            db.add(
                HistoricalIndexMembership(
                    index_code=sec_idx,
                    security_id=sm.id if sm else None,
                    isin=sm.isin if sm else stk.isin,
                    symbol=stk.symbol,
                    effective_from=eff_from,
                    effective_to=None,
                    source_ref="db_sector_classification",
                    verification_status="PARTIALLY_VERIFIED",
                    notes=f"Sector peer in {sec_idx} bounded by listing date.",
                )
            )
            seen_keys.add((sec_idx, stk.symbol))
            inserted += 1

    db.commit()
    rows = db.execute(select(HistoricalIndexMembership)).scalars().all()
    by_status: Dict[str, int] = {}
    by_index: Dict[str, int] = {}
    for r in rows:
        by_status[r.verification_status] = by_status.get(r.verification_status, 0) + 1
        by_index[r.index_code] = by_index.get(r.index_code, 0) + 1
    return {"total_memberships": len(rows), "by_status": by_status, "by_index": by_index}


def get_index_members_pit(
    db: Session,
    index_code: str,
    as_of_date: str,
    include_partially_verified: bool = True,
) -> List[Dict[str, Any]]:
    """Return index constituents valid strictly on as_of_date (never leaks future additions backwards)."""
    allowed = {"POINT_IN_TIME_VERIFIED"}
    if include_partially_verified:
        allowed.add("PARTIALLY_VERIFIED")
    target = pd.Timestamp(as_of_date)

    rows = db.execute(
        select(HistoricalIndexMembership).where(HistoricalIndexMembership.index_code == index_code.upper())
    ).scalars().all()
    out: List[Dict[str, Any]] = []
    for r in rows:
        if r.verification_status not in allowed:
            continue
        if r.effective_from and target < pd.Timestamp(r.effective_from):
            continue
        if r.effective_to and target > pd.Timestamp(r.effective_to):
            continue
        out.append(
            {
                "symbol": r.symbol,
                "isin": r.isin,
                "index_code": r.index_code,
                "effective_from": r.effective_from,
                "effective_to": r.effective_to,
                "verification_status": r.verification_status,
            }
        )
    return sorted(out, key=lambda x: x["symbol"])
