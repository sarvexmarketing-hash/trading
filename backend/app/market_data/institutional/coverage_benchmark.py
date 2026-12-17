"""Phase 16A Module 3: Deterministic Multi-Category Historical Provider Coverage Benchmark."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session

from app.db.models import (
    CorporateActionLedger,
    Exchange,
    HistoricalCandle,
    HistoricalConstituent,
    HistoricalIndexMembership,
    ProviderCoverageBenchmarkRun,
    ProviderOnboardingRecord,
    RawAdjustedBarStore,
    SecurityMaster,
    Stock,
)
from app.market_data.calendar import is_market_holiday
import pandas as pd


@dataclass(frozen=True)
class BenchmarkSecuritySpec:
    symbol: str
    exchange: str
    category: str          # A..J
    category_label: str
    priority_17: bool
    is_active: bool
    expected_isin: Optional[str]


BENCHMARK_UNIVERSE: List[BenchmarkSecuritySpec] = [
    # A. Current NSE large-cap securities
    BenchmarkSecuritySpec("RELIANCE", "NSE", "A", "CURRENT_NSE_LARGE_CAP", False, True, "INE002A01018"),
    BenchmarkSecuritySpec("TCS", "NSE", "A", "CURRENT_NSE_LARGE_CAP", False, True, "INE467B01029"),
    BenchmarkSecuritySpec("INFY", "NSE", "A", "CURRENT_NSE_LARGE_CAP", False, True, "INE009A01021"),
    BenchmarkSecuritySpec("HDFCBANK", "NSE", "A", "CURRENT_NSE_LARGE_CAP", False, True, "INE040A01034"),
    BenchmarkSecuritySpec("ICICIBANK", "NSE", "A", "CURRENT_NSE_LARGE_CAP", False, True, "INE090A01021"),
    # B. Current NSE mid-cap / growth securities
    BenchmarkSecuritySpec("DIXON", "NSE", "B", "CURRENT_NSE_MID_CAP", False, True, "INE935N01020"),
    BenchmarkSecuritySpec("HAL", "NSE", "B", "CURRENT_NSE_MID_CAP", False, True, "INE066F01020"),
    BenchmarkSecuritySpec("MCX", "NSE", "B", "CURRENT_NSE_MID_CAP", False, True, "INE745G01035"),
    BenchmarkSecuritySpec("SUZLON", "NSE", "B", "CURRENT_NSE_MID_CAP", False, True, "INE040H01021"),
    # C. Historical index constituents (removed/demoted NIFTY 50 members)
    BenchmarkSecuritySpec("ZEEL", "NSE", "C", "HISTORICAL_INDEX_CONSTITUENT", True, True, "INE256A01028"),
    BenchmarkSecuritySpec("IDEA", "NSE", "C", "HISTORICAL_INDEX_CONSTITUENT", True, True, "INE669E01016"),
    # D. Delisted companies
    BenchmarkSecuritySpec("DHFL", "NSE", "D", "DELISTED", True, False, "INE202B01012"),
    BenchmarkSecuritySpec("RELCAPITAL", "NSE", "D", "DELISTED", True, False, "INE013A01015"),
    # E. Merged companies
    BenchmarkSecuritySpec("HDFC", "NSE", "E", "MERGED", True, False, "INE001A01036"),
    BenchmarkSecuritySpec("LTI", "NSE", "E", "MERGED", True, False, "INE214T01019"),
    BenchmarkSecuritySpec("MINDTREE", "NSE", "E", "MERGED", True, False, "INE018I01017"),
    BenchmarkSecuritySpec("INFRATEL", "NSE", "E", "MERGED", True, False, "INE121J01017"),
    BenchmarkSecuritySpec("PVR", "NSE", "E", "MERGED", True, False, "INE191H01014"),
    # F. Renamed companies
    BenchmarkSecuritySpec("CADILAHC", "NSE", "F", "RENAMED", True, False, "INE010B01027"),
    BenchmarkSecuritySpec("IBULHSGFIN", "NSE", "F", "RENAMED", True, False, "INE148I01020"),
    BenchmarkSecuritySpec("ZOMATO", "NSE", "F", "RENAMED", True, False, "INE758T01015"),
    # G. Demerged companies
    BenchmarkSecuritySpec("MOTHERSUMI", "NSE", "G", "DEMERGED", True, False, "INE775A01035"),
    BenchmarkSecuritySpec("TATAMOTORS", "NSE", "G", "DEMERGED", True, True, "INE155A01022"),
    # H. Suspended / liquidation-tail companies
    BenchmarkSecuritySpec("RCOM", "NSE", "H", "SUSPENDED", True, False, "INE330H01018"),
    BenchmarkSecuritySpec("JETAIRWAYS", "NSE", "H", "SUSPENDED", True, False, "INE802G01019"),
    # I. Securities with historical ISIN changes
    BenchmarkSecuritySpec("YESBANK", "NSE", "I", "ISIN_CHANGE", True, True, "INE528G01035"),
    # J. BSE-only securities benchmark targets (explicitly checked against Exchange.code == BSE)
    BenchmarkSecuritySpec("BSE500_BENCH", "BSE", "J", "BSE_ONLY", False, True, None),
    BenchmarkSecuritySpec("SENSEX_EQ_PROBE", "BSE", "J", "BSE_ONLY", False, True, None),
]

PROVIDER_ONBOARDING_LINK = {
    "yahoo_finance_delayed": "yahoo_finance_delayed",
    "nse_data_analytics": "nse_cm_bhavcopy_official",
    "bse_india": "bse_eq_bhavcopy_official",
    "zerodha_kite_connect": "zerodha_kite_connect",
    "truedata": "truedata_market_api",
    "cmie_prowessdx": "cmie_prowessdx_archive",
    "eodhd": "eodhd_india_delisted",
}


def _count_weekdays_excl_holidays(start_s: str, end_s: str, exchange: str) -> int:
    start_d = pd.Timestamp(start_s).date()
    end_d = pd.Timestamp(end_s).date()
    total = 0
    for dt in pd.bdate_range(start_d, end_d):
        if not is_market_holiday(dt.date(), exchange):
            total += 1
    return max(total, 1)


def run_provider_coverage_benchmark(
    db: Session,
    provider_id: str = "yahoo_finance_delayed",
    persist: bool = True,
) -> Dict[str, Any]:
    """Evaluate actual verified DB coverage by category (A..J) for a single provider; never hides gaps in one global %."""
    pid = provider_id.strip().lower()
    onb_id = PROVIDER_ONBOARDING_LINK.get(pid, pid)
    onb = db.execute(select(ProviderOnboardingRecord).where(ProviderOnboardingRecord.provider_id == onb_id)).scalar_one_or_none()
    has_live_bars = pid == "yahoo_finance_delayed" or bool(onb and onb.license_verified and onb.connection_status == "CONNECTED")

    sm_map = {
        (s.exchange.upper(), s.primary_symbol.upper()): s
        for s in db.execute(select(SecurityMaster)).scalars().all()
    }
    ca_counts: Dict[str, int] = {}
    for ca in db.execute(select(CorporateActionLedger)).scalars().all():
        ca_counts[ca.symbol.upper()] = ca_counts.get(ca.symbol.upper(), 0) + 1

    const_map: Dict[str, List[HistoricalIndexMembership]] = {}
    for c in db.execute(select(HistoricalIndexMembership)).scalars().all():
        const_map.setdefault(c.symbol.upper(), []).append(c)

    # Reference calendar dates from NIFTY50 1d bars
    nifty_stk = db.execute(
        select(Stock).join(Exchange, Stock.exchange_id == Exchange.id).where(Exchange.code == "NSE", Stock.symbol == "NIFTY50")
    ).scalar_one_or_none()
    ref_session_count = 0
    if nifty_stk:
        ref_session_count = len(
            db.execute(select(HistoricalCandle.timestamp).where(HistoricalCandle.stock_id == nifty_stk.id, HistoricalCandle.timeframe == "1d")).all()
        )

    per_security: List[Dict[str, Any]] = []
    active_covered = active_total = 0
    delisted_covered = delisted_total = 0
    bse_covered = bse_total = 0
    constituent_verified = constituent_total = 0
    ca_covered = ca_total = 0
    session_ratios: List[float] = []

    for spec in BENCHMARK_UNIVERSE:
        key = (spec.exchange.upper(), spec.symbol.upper())
        sm = sm_map.get(key)
        isin = sm.isin if sm else spec.expected_isin
        ca_n = ca_counts.get(spec.symbol.upper(), 0)
        mems = const_map.get(spec.symbol.upper(), [])
        pit_verified_mem = any(m.verification_status == "POINT_IN_TIME_VERIFIED" for m in mems)

        bar_count = 0
        first_dt = None
        last_dt = None
        dup_sessions = 0
        missing_sessions = 0
        completeness_pct = 0.0
        provenance = "UNLICENSED_NO_BARS_INGESTED" if not has_live_bars else "NO_BARS_IN_DB"

        if has_live_bars:
            if pid == "yahoo_finance_delayed":
                stk = db.execute(
                    select(Stock).join(Exchange, Stock.exchange_id == Exchange.id).where(
                        Exchange.code == spec.exchange.upper(),
                        Stock.symbol == spec.symbol.upper(),
                        Stock.instrument_type == "EQUITY",
                    )
                ).scalar_one_or_none()
                if stk:
                    dates = [
                        ts.date().isoformat()
                        for (ts,) in db.execute(
                            select(HistoricalCandle.timestamp)
                            .where(HistoricalCandle.stock_id == stk.id, HistoricalCandle.timeframe == "1d")
                            .order_by(asc(HistoricalCandle.timestamp))
                        ).all()
                    ]
                    bar_count = len(dates)
                    if bar_count > 0:
                        unique_dates = sorted(set(dates))
                        dup_sessions = bar_count - len(unique_dates)
                        first_dt = unique_dates[0]
                        last_dt = unique_dates[-1]
                        expected_sess = _count_weekdays_excl_holidays(first_dt, last_dt, spec.exchange)
                        missing_sessions = max(0, expected_sess - len(unique_dates))
                        denom = max(expected_sess, ref_session_count or expected_sess, 1)
                        completeness_pct = round(min(100.0, (len(unique_dates) / denom) * 100.0), 2)
                        provenance = "yahoo_finance_delayed (PUBLIC_NON_COMMERCIAL)"
            else:
                raw_bars = db.execute(
                    select(RawAdjustedBarStore)
                    .where(
                        RawAdjustedBarStore.exchange == spec.exchange.upper(),
                        RawAdjustedBarStore.symbol == spec.symbol.upper(),
                        RawAdjustedBarStore.source_id == onb_id,
                    )
                    .order_by(asc(RawAdjustedBarStore.bar_date))
                ).scalars().all()
                bar_count = len(raw_bars)
                if bar_count > 0:
                    unique_dates = sorted({r.bar_date for r in raw_bars})
                    dup_sessions = bar_count - len(unique_dates)
                    first_dt = unique_dates[0]
                    last_dt = unique_dates[-1]
                    expected_sess = _count_weekdays_excl_holidays(first_dt, last_dt, spec.exchange)
                    missing_sessions = max(0, expected_sess - len(unique_dates))
                    completeness_pct = round(min(100.0, (len(unique_dates) / max(expected_sess, 1)) * 100.0), 2)
                    provenance = f"{onb_id} (LICENSE_VERIFIED)"

        covered = bool(bar_count > 0 and isin is not None and has_live_bars)

        if spec.exchange == "BSE":
            bse_total += 1
            if covered:
                bse_covered += 1
        elif spec.is_active:
            active_total += 1
            if covered:
                active_covered += 1
            if has_live_bars and bar_count > 0:
                session_ratios.append(completeness_pct)
        else:
            delisted_total += 1
            if covered:
                delisted_covered += 1

        if spec.symbol not in ("BSE500_BENCH", "SENSEX_EQ_PROBE"):
            constituent_total += 1
            if pit_verified_mem and has_live_bars and bar_count > 0:
                constituent_verified += 1
            ca_total += 1
            if ca_n > 0 and bar_count > 0 and has_live_bars:
                ca_covered += 1

        per_security.append(
            {
                "category": spec.category,
                "category_label": spec.category_label,
                "priority_17_entity": spec.priority_17,
                "symbol": spec.symbol,
                "exchange": spec.exchange,
                "isin_available": bool(isin),
                "isin": isin,
                "symbol_mapped": bool(sm is not None),
                "exchange_mapped": bool(sm is not None),
                "first_trading_date": first_dt,
                "last_trading_date": last_dt,
                "historical_bar_count": bar_count,
                "missing_sessions": missing_sessions,
                "duplicate_sessions": dup_sessions,
                "ohlcv_completeness_pct": completeness_pct,
                "corporate_actions_count": ca_n,
                "historical_constituent_status": (
                    "POINT_IN_TIME_VERIFIED" if pit_verified_mem else (mems[0].verification_status if mems else "UNAVAILABLE")
                ),
                "data_provenance": provenance,
                "counted_as_covered": covered,
            }
        )

    category_scores = {
        "active_securities_pct": round((active_covered / max(active_total, 1)) * 100.0, 2),
        "delisted_securities_pct": round((delisted_covered / max(delisted_total, 1)) * 100.0, 2),
        "historical_constituents_pct": round((constituent_verified / max(constituent_total, 1)) * 100.0, 2),
        "corporate_actions_pct": round((ca_covered / max(ca_total, 1)) * 100.0, 2),
        "bse_securities_pct": round((bse_covered / max(bse_total, 1)) * 100.0, 2),
        "historical_sessions_pct": round(sum(session_ratios) / len(session_ratios), 2) if session_ratios else 0.0,
        "breakdown_counts": {
            "active": f"{active_covered}/{active_total}",
            "delisted_merged_renamed": f"{delisted_covered}/{delisted_total}",
            "pit_constituents_verified": f"{constituent_verified}/{constituent_total}",
            "corporate_actions_verified": f"{ca_covered}/{ca_total}",
            "bse_only": f"{bse_covered}/{bse_total}",
        },
    }

    run_id = f"BMK-{uuid.uuid4().hex[:10].upper()}"
    summary_text = (
        f"Provider={pid} | Active={category_scores['active_securities_pct']}% ({active_covered}/{active_total}) | "
        f"Delisted/Transitioned={category_scores['delisted_securities_pct']}% ({delisted_covered}/{delisted_total}) | "
        f"PIT Constituents={category_scores['historical_constituents_pct']}% | "
        f"BSE={category_scores['bse_securities_pct']}%"
    )

    if persist:
        rec = ProviderCoverageBenchmarkRun(
            benchmark_run_id=run_id,
            provider_id=pid,
            securities_evaluated=len(per_security),
            category_scores=category_scores,
            per_security_results=per_security,
            provenance_summary=summary_text,
        )
        db.add(rec)
        db.commit()

    return {
        "benchmark_run_id": run_id,
        "provider_id": pid,
        "securities_evaluated": len(per_security),
        "category_scores": category_scores,
        "provenance_summary": summary_text,
        "per_security_results": per_security,
    }


def list_coverage_benchmarks(db: Session, limit: int = 20) -> Dict[str, Any]:
    rows = db.execute(
        select(ProviderCoverageBenchmarkRun).order_by(desc(ProviderCoverageBenchmarkRun.created_at)).limit(limit)
    ).scalars().all()
    latest_by_provider: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        if r.provider_id not in latest_by_provider:
            latest_by_provider[r.provider_id] = {
                "benchmark_run_id": r.benchmark_run_id,
                "provider_id": r.provider_id,
                "securities_evaluated": r.securities_evaluated,
                "category_scores": r.category_scores,
                "provenance_summary": r.provenance_summary,
                "per_security_results": r.per_security_results,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
    return {
        "total_runs": len(rows),
        "latest_by_provider": list(latest_by_provider.values()),
    }
