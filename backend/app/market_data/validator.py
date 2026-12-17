"""OHLCV validation, duplicate prevention, missing candle detection, and corporate action adjustments."""

from dataclasses import dataclass
from datetime import datetime, timedelta
import math
from typing import Dict, List, Tuple

from app.market_data.base import CandleDTO
from app.market_data.calendar import EXCHANGE_SCHEDULES, IST, is_trading_day, normalize_utc


TIMEFRAME_DELTAS: Dict[str, timedelta] = {
    "1m": timedelta(minutes=1),
    "5m": timedelta(minutes=5),
    "15m": timedelta(minutes=15),
    "30m": timedelta(minutes=30),
    "1h": timedelta(hours=1),
    "1d": timedelta(days=1),
    "1wk": timedelta(weeks=1),
}


@dataclass
class ValidationReport:
    total_input: int
    valid_count: int
    duplicates_removed: int
    invalid_removed: int
    missing_timestamps: List[datetime]
    warnings: List[str]


def validate_and_deduplicate_candles(
    candles: List[CandleDTO],
    exchange: str = "NSE",
    timeframe: str = "1d",
) -> Tuple[List[CandleDTO], ValidationReport]:
    """Validate OHLCV bounds, normalize timestamps to UTC, deduplicate, and detect gaps."""
    seen: Dict[datetime, CandleDTO] = {}
    duplicates = 0
    invalid = 0
    warnings: List[str] = []

    for c in candles:
        ts_utc = normalize_utc(c.timestamp)
        vals = (c.open, c.high, c.low, c.close)
        if any(v is None or math.isnan(v) or math.isinf(v) or v <= 0 for v in vals):
            invalid += 1
            continue
        if c.high < max(c.open, c.close, c.low) or c.low > min(c.open, c.close, c.high):
            invalid += 1
            continue
        if c.volume < 0:
            invalid += 1
            continue

        normalized = CandleDTO(
            symbol=c.symbol.upper(),
            exchange=c.exchange.upper(),
            timeframe=c.timeframe,
            timestamp=ts_utc,
            open=round(float(c.open), 4),
            high=round(float(c.high), 4),
            low=round(float(c.low), 4),
            close=round(float(c.close), 4),
            volume=int(c.volume),
            vwap=round(float(c.vwap), 4) if c.vwap is not None else round((c.high + c.low + c.close) / 3.0, 4),
            data_source=c.data_source,
            adjusted_close=round(float(c.adjusted_close), 4) if c.adjusted_close is not None else round(float(c.close), 4),
            is_adjusted=c.is_adjusted,
        )
        if ts_utc in seen:
            duplicates += 1
        seen[ts_utc] = normalized

    sorted_candles = sorted(seen.values(), key=lambda x: x.timestamp)
    missing = detect_missing_candles(sorted_candles, timeframe=timeframe, exchange=exchange)

    if invalid > 0:
        warnings.append(f"Dropped {invalid} invalid OHLCV records.")
    if duplicates > 0:
        warnings.append(f"Deduplicated {duplicates} overlapping candles.")
    if missing:
        warnings.append(f"Detected {len(missing)} missing expected candle slots.")

    return sorted_candles, ValidationReport(
        total_input=len(candles),
        valid_count=len(sorted_candles),
        duplicates_removed=duplicates,
        invalid_removed=invalid,
        missing_timestamps=missing,
        warnings=warnings,
    )


def detect_missing_candles(
    sorted_candles: List[CandleDTO],
    timeframe: str = "1d",
    exchange: str = "NSE",
) -> List[datetime]:
    """Detect gaps between consecutive candles accounting for weekends & market holidays."""
    if len(sorted_candles) < 2:
        return []

    missing: List[datetime] = []
    if timeframe == "1d":
        exch_tz = EXCHANGE_SCHEDULES.get(exchange, {}).get("tz", IST)
        for i in range(1, len(sorted_candles)):
            prev_d = sorted_candles[i - 1].timestamp.astimezone(exch_tz).date()
            curr_d = sorted_candles[i].timestamp.astimezone(exch_tz).date()
            cursor = prev_d + timedelta(days=1)
            while cursor < curr_d:
                if is_trading_day(cursor, exchange=exchange):
                    missing.append(datetime(cursor.year, cursor.month, cursor.day, tzinfo=exch_tz))
                cursor += timedelta(days=1)
    elif timeframe in TIMEFRAME_DELTAS and timeframe != "1wk":
        delta = TIMEFRAME_DELTAS[timeframe]
        for i in range(1, len(sorted_candles)):
            t_prev = sorted_candles[i - 1].timestamp
            t_curr = sorted_candles[i].timestamp
            if t_prev.date() == t_curr.date() and (t_curr - t_prev) > delta:
                cursor = t_prev + delta
                while cursor < t_curr:
                    missing.append(cursor)
                    cursor += delta

    return missing


def apply_corporate_action_adjustment(
    candles: List[CandleDTO],
    ex_date: datetime,
    ratio: float,
) -> List[CandleDTO]:
    """Adjust pre-ex-date OHLC and volume for splits/bonus (e.g. 1:2 split -> ratio=0.5)."""
    if ratio <= 0:
        raise ValueError("Corporate action adjustment ratio must be positive.")
    ex_utc = normalize_utc(ex_date)
    adjusted: List[CandleDTO] = []
    for c in candles:
        if normalize_utc(c.timestamp) < ex_utc:
            adjusted.append(
                CandleDTO(
                    symbol=c.symbol,
                    exchange=c.exchange,
                    timeframe=c.timeframe,
                    timestamp=c.timestamp,
                    open=round(c.open * ratio, 4),
                    high=round(c.high * ratio, 4),
                    low=round(c.low * ratio, 4),
                    close=round(c.close * ratio, 4),
                    volume=int(round(c.volume / ratio)),
                    vwap=round(c.vwap * ratio, 4) if c.vwap is not None else None,
                    data_source=c.data_source,
                    adjusted_close=round((c.adjusted_close or c.close) * ratio, 4),
                    is_adjusted=True,
                )
            )
        else:
            adjusted.append(c)
    return adjusted
