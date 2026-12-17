"""Phase 14 Module 7: Automated 11-Check Data Reconciliation & Quality Engine.

NEVER silently modifies original prices (`auto_corrected=False` invariant).
"""

from __future__ import annotations

from typing import Any, Dict, List
import uuid

from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from app.db.models import (
    CorporateActionLedger,
    DataReconciliationIssue,
    Exchange,
    HistoricalCandle,
    HistoricalIndexMembership,
    SecurityMaster,
    Stock,
)
from app.market_data.calendar import is_market_holiday


def run_data_reconciliation(db: Session) -> Dict[str, Any]:
    """Execute all 11 quality/reconciliation checks across DB candles, constituents, CA & security master."""
    run_id = f"REC-{uuid.uuid4().hex[:10].upper()}"
    issues: List[Dict[str, Any]] = []

    def _add(
        severity: str,
        category: str,
        exchange: str,
        symbol: str | None,
        bar_date: str | None,
        orig: dict,
        action: str,
        details: str,
    ) -> None:
        issues.append(
            {
                "reconciliation_run_id": run_id,
                "severity": severity,
                "category": category,
                "exchange": exchange,
                "symbol": symbol,
                "bar_date": bar_date,
                "original_values": orig,
                "proposed_action": action,
                "auto_corrected": False,
                "details": details,
            }
        )

    # Reference calendar from NIFTY50 1d bars
    nifty_stk = db.execute(
        select(Stock).join(Exchange, Stock.exchange_id == Exchange.id).where(Exchange.code == "NSE", Stock.symbol == "NIFTY50")
    ).scalar_one_or_none()
    ref_dates = set()
    nifty_ret_by_date: Dict[str, float] = {}
    if nifty_stk:
        nrows = db.execute(
            select(HistoricalCandle)
            .where(HistoricalCandle.stock_id == nifty_stk.id, HistoricalCandle.timeframe == "1d")
            .order_by(asc(HistoricalCandle.timestamp))
        ).scalars().all()
        prev_c = None
        for r in nrows:
            d_s = r.timestamp.date().isoformat()
            ref_dates.add(d_s)
            if prev_c and prev_c > 0:
                nifty_ret_by_date[d_s] = (float(r.close) - prev_c) / prev_c
            prev_c = float(r.close)

    # Active equities + candles check (OHLC, duplicates, missing sessions, zero vol, extreme jumps)
    stocks = db.execute(
        select(Stock, Exchange.code).join(Exchange, Stock.exchange_id == Exchange.id).where(Stock.instrument_type == "EQUITY").order_by(Stock.symbol.asc())
    ).all()

    zero_vol_total = 0
    extreme_jump_total = 0
    missing_slot_syms = 0
    ohlc_err_total = 0
    dup_err_total = 0

    by_sym_close_map: Dict[str, Dict[str, float]] = {}
    for stk, ex_code in stocks:
        rows = db.execute(
            select(HistoricalCandle)
            .where(HistoricalCandle.stock_id == stk.id, HistoricalCandle.timeframe == "1d")
            .order_by(asc(HistoricalCandle.timestamp))
        ).scalars().all()
        if not rows:
            continue

        seen_dates = set()
        sym_dates = set()
        c_map: Dict[str, float] = {}
        prev_c = None
        for r in rows:
            d_s = r.timestamp.date().isoformat()
            c_map[d_s] = float(r.close)
            if d_s in seen_dates:
                dup_err_total += 1
                if dup_err_total <= 5:
                    _add("HIGH", "DUPLICATE_CANDLE", ex_code, stk.symbol, d_s, {"close": r.close}, "Deduplicate keeping primary exchange settlement bar.", f"Duplicate date {d_s} observed.")
            seen_dates.add(d_s)
            sym_dates.add(d_s)

            op, hi, lo, cl, vol = float(r.open), float(r.high), float(r.low), float(r.close), int(r.volume)
            if hi < max(op, cl, lo) or lo > min(op, cl, hi) or min(op, hi, lo, cl) <= 0:
                ohlc_err_total += 1
                if ohlc_err_total <= 5:
                    _add("CRITICAL", "OHLC_INCONSISTENCY", ex_code, stk.symbol, d_s, {"open": op, "high": hi, "low": lo, "close": cl}, "Quarantine invalid bar & replace from official exchange Bhavcopy.", "OHLC bound violation.")

            if vol <= 0:
                zero_vol_total += 1
                if zero_vol_total <= 5:
                    _add("LOW", "ZERO_VOLUME", ex_code, stk.symbol, d_s, {"volume": vol, "close": cl}, "Retain raw bar; enforce zero-volume execution block in simulators.", f"Zero volume recorded on {d_s}.")

            if prev_c and prev_c > 0:
                chg = abs((cl - prev_c) / prev_c)
                if chg >= 0.22:
                    extreme_jump_total += 1
                    if extreme_jump_total <= 8:
                        _add(
                            "MEDIUM",
                            "EXTREME_PRICE_CHANGE",
                            ex_code,
                            stk.symbol,
                            d_s,
                            {"prev_close": round(prev_c, 2), "close": round(cl, 2), "pct_change": round(chg * 100.0, 2)},
                            "Verify against NSE circuit limits or unadjusted split/bonus ex-date; DO NOT auto-alter.",
                            f"Single-session move of {chg*100.0:.2f}% observed.",
                        )
            prev_c = cl
        by_sym_close_map[stk.symbol] = c_map

        if ref_dates:
            min_d = min(sym_dates)
            max_d = max(sym_dates)
            expected_span = {d for d in ref_dates if min_d <= d <= max_d and not is_market_holiday(pd.Timestamp(d).date(), ex_code)}
            missing = sorted(expected_span - sym_dates)
            if missing:
                missing_slot_syms += 1
                _add(
                    "MEDIUM",
                    "MISSING_SESSION",
                    ex_code,
                    stk.symbol,
                    missing[0],
                    {"missing_count": len(missing), "sample_dates": missing[:3]},
                    "Cross-check exchange suspension / listing halt before imputing.",
                    f"{len(missing)} missing trading session(s) inside active span {min_d}..{max_d}.",
                )

    # 6 & 7. Split & Dividend discontinuities on CorporateActionLedger dates
    cas = db.execute(select(CorporateActionLedger)).scalars().all()
    for ca in cas:
        cmap = by_sym_close_map.get(ca.symbol)
        if not cmap:
            continue
        sorted_ds = sorted(cmap.keys())
        prior_ds = [d for d in sorted_ds if d < ca.ex_date]
        on_or_after = [d for d in sorted_ds if d >= ca.ex_date]
        if prior_ds and on_or_after:
            c_before = cmap[prior_ds[-1]]
            c_after = cmap[on_or_after[0]]
            jump = abs((c_after - c_before) / max(1e-6, c_before))
            if ca.action_type in ("SPLIT", "BONUS") and jump >= 0.30:
                _add(
                    "HIGH",
                    "SPLIT_DISCONTINUITY",
                    ca.exchange,
                    ca.symbol,
                    ca.ex_date,
                    {"close_before": c_before, "close_after": c_after, "jump_pct": round(jump * 100.0, 2)},
                    "Apply CA price_adjustment_factor strictly if raw unadjusted series.",
                    f"Large discontinuity ({jump*100:.1f}%) across {ca.action_type} ex-date {ca.ex_date}.",
                )
            elif ca.action_type == "DIVIDEND" and jump >= 0.08:
                _add(
                    "LOW",
                    "DIVIDEND_DISCONTINUITY",
                    ca.exchange,
                    ca.symbol,
                    ca.ex_date,
                    {"close_before": c_before, "close_after": c_after, "jump_pct": round(jump * 100.0, 2)},
                    "Verify ex-dividend total-return factor alignment.",
                    f"Price change {jump*100:.1f}% across dividend ex-date {ca.ex_date}.",
                )

    # 8. Symbol mapping / missing ISIN errors
    no_isin = db.execute(select(SecurityMaster).where(SecurityMaster.isin.is_(None))).scalars().all()
    for sm in no_isin:
        _add(
            "HIGH",
            "SYMBOL_MAPPING_ERROR",
            sm.exchange,
            sm.primary_symbol,
            None,
            {"symbol": sm.primary_symbol, "isin": None},
            "Map official NSDL/CDSL ISIN from NSE/BSE master file.",
            f"SecurityMaster entry {sm.exchange}:{sm.primary_symbol} lacks permanent ISIN.",
        )

    # 9. Missing historical index constituents
    unavail_idx = db.execute(
        select(HistoricalIndexMembership).where(HistoricalIndexMembership.verification_status == "UNAVAILABLE")
    ).scalars().all()
    for um in unavail_idx:
        _add(
            "HIGH",
            "MISSING_CONSTITUENTS",
            "NSE" if "NIFTY" in um.index_code else "BSE",
            um.symbol,
            None,
            {"index_code": um.index_code, "source_ref": um.source_ref},
            "Ingest licensed historical quarterly constituent snapshot archive.",
            f"{um.index_code} historical constituent archive unavailable ({um.notes}).",
        )

    # 10. Delisted security coverage gap
    delisted_gaps = db.execute(
        select(SecurityMaster).where(SecurityMaster.verification_status == "SURVIVORSHIP_BIASED")
    ).scalars().all()
    if delisted_gaps:
        _add(
            "CRITICAL",
            "DELISTED_COVERAGE_GAP",
            "NSE",
            None,
            None,
            {"missing_symbols": sorted(s.primary_symbol for s in delisted_gaps), "count": len(delisted_gaps)},
            "Ingest historical NSE CM Bhavcopy up to each delisting_date; retain SURVIVORSHIP_BIASED flag until resolved.",
            f"{len(delisted_gaps)} delisted/merged NSE constituents have zero vendor OHLCV bars.",
        )

    # 11. Cross-source / Cross-benchmark discrepancy (NIFTY50 vs SENSEX daily return correlation & max spread)
    sensex_stk = db.execute(
        select(Stock).join(Exchange, Stock.exchange_id == Exchange.id).where(Stock.symbol == "SENSEX")
    ).scalar_one_or_none()
    if sensex_stk and nifty_ret_by_date:
        srows = db.execute(
            select(HistoricalCandle)
            .where(HistoricalCandle.stock_id == sensex_stk.id, HistoricalCandle.timeframe == "1d")
            .order_by(asc(HistoricalCandle.timestamp))
        ).scalars().all()
        s_ret = {}
        prev_s = None
        for r in srows:
            ds = r.timestamp.date().isoformat()
            if prev_s and prev_s > 0:
                s_ret[ds] = (float(r.close) - prev_s) / prev_s
            prev_s = float(r.close)
        common = sorted(set(nifty_ret_by_date.keys()) & set(s_ret.keys()))
        if common:
            diffs = [(d, abs(nifty_ret_by_date[d] - s_ret[d])) for d in common]
            worst_d, worst_diff = max(diffs, key=lambda x: x[1])
            if worst_diff > 0.03:
                _add(
                    "MEDIUM",
                    "CROSS_SOURCE_DISCREPANCY",
                    "NSE/BSE",
                    "NIFTY50_vs_SENSEX",
                    worst_d,
                    {"max_daily_spread_pct": round(worst_diff * 100.0, 2), "common_days": len(common)},
                    "Inspect holiday mismatch or stale tick alignment between NSE & BSE feeds.",
                    f"Cross-exchange NIFTY50 vs SENSEX daily spread reached {worst_diff*100:.2f}% on {worst_d}.",
                )
            else:
                _add(
                    "INFO",
                    "CROSS_SOURCE_ALIGNMENT_OK",
                    "NSE/BSE",
                    "NIFTY50_vs_SENSEX",
                    common[-1],
                    {"common_days": len(common), "max_daily_spread_pct": round(worst_diff * 100.0, 2)},
                    "No corrective action needed; BSE equity cash feed still pending.",
                    f"NIFTY50 vs SENSEX aligned over {len(common)} common days (max daily spread {worst_diff*100:.2f}%).",
                )

    # Aggregate rollup note for zero-vol / extreme-jumps / OHLC
    _add(
        "INFO",
        "RECONCILIATION_AGGREGATE_STATS",
        "NSE",
        None,
        None,
        {
            "ohlc_errors": ohlc_err_total,
            "duplicate_candles": dup_err_total,
            "zero_volume_bars": zero_vol_total,
            "extreme_22pct_moves": extreme_jump_total,
            "symbols_with_missing_sessions": missing_slot_syms,
        },
        "Originals retained unmodified (auto_corrected=False).",
        f"Scanned {len(stocks)} active DB equities: ohlc_err={ohlc_err_total}, dup={dup_err_total}, zero_vol={zero_vol_total}, extreme_moves={extreme_jump_total}, missing_session_syms={missing_slot_syms}.",
    )

    for iss in issues:
        db.add(DataReconciliationIssue(**iss))
    db.commit()

    sev_counts: Dict[str, int] = {}
    for i in issues:
        sev_counts[i["severity"]] = sev_counts.get(i["severity"], 0) + 1

    return {
        "reconciliation_run_id": run_id,
        "total_issues": len(issues),
        "severity_counts": sev_counts,
        "aggregates": {
            "ohlc_errors": ohlc_err_total,
            "duplicate_candles": dup_err_total,
            "zero_volume_bars": zero_vol_total,
            "extreme_22pct_moves": extreme_jump_total,
            "symbols_with_missing_sessions": missing_slot_syms,
        },
        "issues": issues,
    }


import pandas as pd  # noqa: E402
