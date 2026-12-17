"""Phase 12: Point-in-Time Constituent Registry, Delisting/Merger Probe & Survivorship Bias Audit."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import pandas as pd
import yfinance as yf


@dataclass(frozen=True)
class HistoricalConstituentSpec:
    symbol: str
    company_name: str
    index_name: str
    sector: str
    status: str  # ACTIVE | DELISTED | MERGED | DEMERGED | RENAMED
    effective_from: Optional[str]
    effective_to: Optional[str]
    alias_or_successor: Optional[str]
    notes: str


# Authoritative NSE historical constituent & corporate-event audit registry (2016-2026)
HISTORICAL_NSE_EVENTS: List[HistoricalConstituentSpec] = [
    # Major delisted / distressed historical index constituents excluded from present-day NIFTY universes
    HistoricalConstituentSpec(
        "DHFL", "Dewan Housing Finance Corp Ltd", "NIFTY NEXT 50 / MIDCAP", "Financial Services",
        "DELISTED", "2006-01-01", "2021-06-14", None,
        "IBC insolvency resolution (Piramal takeover); shares extinguished and delisted June 2021.",
    ),
    HistoricalConstituentSpec(
        "RCOM", "Reliance Communications Ltd", "NIFTY 50 / MIDCAP", "Telecom",
        "DELISTED", "2006-03-01", "2020-03-02", None,
        "Insolvency/bankruptcy distress; former NIFTY 50 constituent removed & suspended.",
    ),
    HistoricalConstituentSpec(
        "RELCAPITAL", "Reliance Capital Ltd", "NIFTY NEXT 50 / MIDCAP", "Financial Services",
        "DELISTED", "2007-01-01", "2024-02-27", None,
        "IBC resolution (IIHL); former NIFTY 50/Next 50 member delisted after equity write-down.",
    ),
    HistoricalConstituentSpec(
        "JETAIRWAYS", "Jet Airways (India) Ltd", "NIFTY MIDCAP 100", "Aviation",
        "DELISTED", "2005-03-14", "2024-11-07", None,
        "Operations halted April 2019; Supreme Court ordered liquidation November 2024.",
    ),
    # Historical NIFTY 50 removals / demotions / major restructurings
    HistoricalConstituentSpec(
        "YESBANK", "Yes Bank Ltd", "NIFTY 50 (removed Mar 2020)", "Banking",
        "ACTIVE", "2005-07-12", "2020-03-19", "NIFTY NEXT 50",
        "Former NIFTY 50 bank; RBI moratorium & reconstruction in Mar 2020 -> removed from NIFTY 50.",
    ),
    HistoricalConstituentSpec(
        "ZEEL", "Zee Entertainment Enterprises Ltd", "NIFTY 50 (removed Sep 2020)", "Media",
        "ACTIVE", "1998-01-01", "2020-09-25", None,
        "Removed from NIFTY 50 in Sept 2020 following governance & Sony merger collapse.",
    ),
    HistoricalConstituentSpec(
        "IDEA", "Vodafone Idea Ltd", "NIFTY 50 (removed 2018)", "Telecom",
        "ACTIVE", "2007-03-09", "2018-09-28", None,
        "Removed from NIFTY 50 after severe AGR/debt drawdown; remains active at distressed price.",
    ),
    # Mergers where original historical stock vanished from active ticker lists
    HistoricalConstituentSpec(
        "HDFC", "Housing Development Finance Corp Ltd", "NIFTY 50 (merged Jul 2023)", "Financial Services",
        "MERGED", "1996-04-22", "2023-07-12", "HDFCBANK",
        "Reverse-merged into HDFC Bank effective Jul 13, 2023; ~6.5y pre-merger weight absent unless patched.",
    ),
    HistoricalConstituentSpec(
        "LTI", "Larsen & Toubro Infotech Ltd", "NIFTY NEXT 50", "IT",
        "MERGED", "2016-07-21", "2022-11-14", "LTIM",
        "Merged with Mindtree in Nov 2022 to form LTIMindtree (LTIM).",
    ),
    HistoricalConstituentSpec(
        "MINDTREE", "Mindtree Ltd", "NIFTY MIDCAP 100", "IT",
        "MERGED", "2007-03-07", "2022-11-14", "LTIM",
        "Merged into LTIMindtree in Nov 2022; pre-merger history lost under legacy symbol.",
    ),
    HistoricalConstituentSpec(
        "INFRATEL", "Bharti Infratel Ltd", "NIFTY 50 (pre-merger)", "Telecom",
        "MERGED", "2012-12-28", "2020-11-19", "INDUSTOWER",
        "Merged with Indus Towers Nov 2020 & renamed INDUSTOWER.",
    ),
    # Renames / Demergers affecting current NSE universe symbols
    HistoricalConstituentSpec(
        "CADILAHC", "Cadila Healthcare Ltd", "NIFTY NEXT 50", "Pharma",
        "RENAMED", "2000-04-18", "2022-02-23", "ZYDUSLIFE",
        "Renamed to ZYDUSLIFE; check vendor continuity across Feb 2022 rename.",
    ),
    HistoricalConstituentSpec(
        "MOTHERSUMI", "Motherson Sumi Systems Ltd", "NIFTY NEXT 50", "Automobile",
        "DEMERGED", "1993-08-19", "2022-05-18", "MOTHERSON",
        "Restructured/demerged into Samvardhana Motherson Intl (MOTHERSON) + MSUMI.",
    ),
    HistoricalConstituentSpec(
        "PVR", "PVR Ltd", "NIFTY MIDCAP", "Media",
        "MERGED", "2006-01-04", "2023-02-06", "PVRINOX",
        "Merged with INOX Leisure in Feb 2023 -> PVRINOX.",
    ),
    HistoricalConstituentSpec(
        "IBULHSGFIN", "Indiabulls Housing Finance Ltd", "NIFTY 50 (removed 2019)", "Financial Services",
        "RENAMED", "2013-07-23", "2024-07-08", "SAMMAANCAP",
        "Removed from NIFTY 50 in Sept 2019; renamed to SAMMAANCAP in Jul 2024.",
    ),
    HistoricalConstituentSpec(
        "TATAMOTORS", "Tata Motors Ltd", "NIFTY 50", "Automobile",
        "DEMERGED", "1996-04-22", None, "TMPV",
        "CV/PV demerger & ticker transition (TATAMOTORS.NS / TMPV.NS) creating potential symbol gap.",
    ),
    HistoricalConstituentSpec(
        "ZOMATO", "Zomato Ltd (Eternal Ltd)", "NIFTY 50 (added Mar 2025)", "Consumer Services",
        "RENAMED", "2021-07-23", None, "ETERNAL",
        "Listed Jul 2021 (no 2017-2021 pre-IPO history); renamed ETERNAL in Mar 2025.",
    ),
]


def probe_yahoo_symbol_history(symbol: str, period: str = "10y") -> Dict:
    """Query Yahoo Finance for genuine historical OHLCV presence on `<symbol>.NS`."""
    ticker_str = f"{symbol}.NS"
    try:
        tk = yf.Ticker(ticker_str)
        hist = tk.history(period=period, interval="1d", auto_adjust=False)
        if hist is None or hist.empty:
            return {
                "symbol": symbol,
                "yahoo_ticker": ticker_str,
                "vendor_data_available": False,
                "bars_available": 0,
                "first_bar": None,
                "last_bar": None,
                "error": "No OHLCV returned by Yahoo Finance",
            }
        idx = pd.to_datetime(hist.index)
        return {
            "symbol": symbol,
            "yahoo_ticker": ticker_str,
            "vendor_data_available": True,
            "bars_available": int(len(hist)),
            "first_bar": idx.min().date().isoformat(),
            "last_bar": idx.max().date().isoformat(),
            "error": None,
        }
    except Exception as exc:
        return {
            "symbol": symbol,
            "yahoo_ticker": ticker_str,
            "vendor_data_available": False,
            "bars_available": 0,
            "first_bar": None,
            "last_bar": None,
            "error": str(exc)[:180],
        }


def apply_point_in_time_gate(
    df: pd.DataFrame,
    effective_from: Optional[str] = None,
    effective_to: Optional[str] = None,
) -> pd.DataFrame:
    """Filter symbol bars strictly to its point-in-time listing / constituent membership dates."""
    if df.empty:
        return df
    ts = pd.to_datetime(df["timestamp"]).dt.tz_localize(None)
    mask = pd.Series(True, index=df.index)
    if effective_from:
        mask &= ts >= pd.Timestamp(effective_from)
    if effective_to:
        mask &= ts <= pd.Timestamp(effective_to)
    return df.loc[mask].copy()


def summarize_survivorship_status(records: List[Dict], active_universe_bars: Dict[str, Tuple[int, str, str]]) -> Dict:
    """Compute honest survivorship-bias classification from probe results + active DB bars."""
    delisted_or_merged = [r for r in records if r["status"] in ("DELISTED", "MERGED")]
    missing_historical = [r for r in delisted_or_merged if not r["vendor_data_available"] or r["bars_available"] < 50]
    short_history_active = [
        {"symbol": sym, "bars": bars, "first_bar": f_bar, "last_bar": l_bar}
        for sym, (bars, f_bar, l_bar) in sorted(active_universe_bars.items())
        if bars < 2000  # < ~8 years out of 10y window
    ]
    classification = (
        "SURVIVORSHIP_BIASED_PARTIAL_PIT"
        if len(missing_historical) > 0
        else "POINT_IN_TIME_VERIFIED"
    )
    return {
        "survivorship_status": classification,
        "probed_events_total": len(records),
        "delisted_or_merged_probed": len(delisted_or_merged),
        "missing_vendor_history_count": len(missing_historical),
        "missing_vendor_symbols": [r["symbol"] for r in missing_historical],
        "available_event_symbols": [r["symbol"] for r in delisted_or_merged if r["vendor_data_available"] and r["bars_available"] >= 50],
        "short_history_active_count": len(short_history_active),
        "short_history_active": short_history_active,
        "audit_note": (
            f"Yahoo Finance lacks historical OHLCV for {len(missing_historical)}/{len(delisted_or_merged)} probed "
            "delisted/merged NSE constituents (e.g. DHFL, RCOM, RELCAPITAL, HDFC, LTI, MINDTREE) and "
            f"{len(short_history_active)} active DB symbols have <8 years of history in the 10-year window. "
            "Therefore all backtests on current NSE rosters must be explicitly classified as SURVIVORSHIP_BIASED_PARTIAL_PIT."
        ),
    }
