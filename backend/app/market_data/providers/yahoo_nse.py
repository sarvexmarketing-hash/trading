"""Delayed public Yahoo Finance provider adapter for NSE/BSE symbols.

Returns genuine historical & delayed exchange data from Yahoo Finance.
Explicitly marks all data as DELAYED (or STALE if older than thresholds).
Never pretends delayed feeds are real-time exchange streams and never substitutes demo data.
"""

from datetime import datetime, timedelta
import math
from typing import Dict, List

import pandas as pd
import yfinance as yf

from app.market_data.base import (
    CandleDTO,
    CorporateActionDTO,
    DataFreshness,
    MarketDataProvider,
    SnapshotDTO,
)
from app.market_data.calendar import UTC, classify_data_freshness, get_market_status, normalize_utc
from app.market_data.reliability import get_provider_monitor

INDEX_TICKER_MAP: Dict[str, str] = {
    "NIFTY50": "^NSEI",
    "NIFTYBANK": "^NSEBANK",
    "SENSEX": "^BSESN",
    "NIFTYNEXT50": "^NSMIDCP",
    "NIFTYMIDCAP100": "^NSEMDCP50",
    "NIFTYIT": "^CNXIT",
    "NIFTYPHARMA": "^CNXPHARMA",
    "NIFTYAUTO": "^CNXAUTO",
    "NIFTYFMCG": "^CNXFMCG",
    "NIFTYMETAL": "^CNXMETAL",
}

# Post-demerger / corporate ticker remapping on Yahoo Finance
EQUITY_ALIAS_MAP: Dict[str, str] = {
    "TATAMOTORS": "TMPV",
    "ZOMATO": "ETERNAL",
}

MAX_LOOKBACK_DAYS_BY_TF: Dict[str, int] = {
    "1m": 7,
    "5m": 55,
    "15m": 55,
    "30m": 55,
    "1h": 700,
    "1d": 3650,
    "1wk": 3650,
}


class YahooDelayedProvider(MarketDataProvider):
    @property
    def provider_name(self) -> str:
        return "yahoo_finance_delayed"

    @property
    def default_freshness(self) -> DataFreshness:
        return DataFreshness.DELAYED

    def _to_yahoo_symbol(self, symbol: str, exchange: str) -> str:
        sym = symbol.upper()
        if sym in INDEX_TICKER_MAP:
            return INDEX_TICKER_MAP[sym]
        mapped = EQUITY_ALIAS_MAP.get(sym, sym)
        suffix = ".NS" if exchange.upper() == "NSE" else ".BO" if exchange.upper() == "BSE" else ""
        return f"{mapped}{suffix}"

    def fetch_candles(
        self,
        symbol: str,
        exchange: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> List[CandleDTO]:
        interval_map = {
            "1m": "1m",
            "5m": "5m",
            "15m": "15m",
            "30m": "30m",
            "1h": "60m",
            "1d": "1d",
            "1wk": "1wk",
        }
        yf_interval = interval_map.get(timeframe, "1d")
        max_days = MAX_LOOKBACK_DAYS_BY_TF.get(timeframe, 750)
        end_utc = normalize_utc(end)
        start_utc = max(normalize_utc(start), end_utc - timedelta(days=max_days))

        y_sym = self._to_yahoo_symbol(symbol, exchange)
        monitor = get_provider_monitor()

        def _call():
            ticker = yf.Ticker(y_sym)
            return ticker.history(start=start_utc, end=end_utc, interval=yf_interval, auto_adjust=True)

        df = monitor.execute_with_retry(self.provider_name, _call)
        if df is None or df.empty:
            return []

        df = df.dropna(subset=["Open", "High", "Low", "Close"])
        candles: List[CandleDTO] = []
        for idx, row in df.iterrows():
            ts = normalize_utc(idx.to_pydatetime())
            o, h, l, c = float(row["Open"]), float(row["High"]), float(row["Low"]), float(row["Close"])
            if any(math.isnan(x) or math.isinf(x) or x <= 0 for x in (o, h, l, c)):
                continue
            raw_vol = row.get("Volume", 0)
            v = int(raw_vol) if raw_vol is not None and not pd.isna(raw_vol) and raw_vol >= 0 else 0
            candles.append(
                CandleDTO(
                    symbol=symbol.upper(),
                    exchange=exchange.upper(),
                    timeframe=timeframe,
                    timestamp=ts,
                    open=round(o, 2),
                    high=round(max(h, o, c), 2),
                    low=round(min(l, o, c), 2),
                    close=round(c, 2),
                    volume=v,
                    vwap=round((h + l + c) / 3.0, 2),
                    data_source=self.provider_name,
                    adjusted_close=round(c, 2),
                    is_adjusted=True,
                )
            )
        return candles

    def fetch_corporate_actions(self, symbol: str, exchange: str) -> List[CorporateActionDTO]:
        y_sym = self._to_yahoo_symbol(symbol, exchange)
        if y_sym.startswith("^"):
            return []
        try:
            ticker = yf.Ticker(y_sym)
            actions: List[CorporateActionDTO] = []
            splits = ticker.splits
            if splits is not None and not splits.empty:
                for idx, val in splits.tail(5).items():
                    if float(val) > 0:
                        actions.append(
                            CorporateActionDTO(
                                symbol=symbol.upper(),
                                exchange=exchange.upper(),
                                action_type="SPLIT",
                                ex_date=normalize_utc(idx.to_pydatetime()),
                                value=round(float(val), 4),
                            )
                        )
            divs = ticker.dividends
            if divs is not None and not divs.empty:
                for idx, val in divs.tail(5).items():
                    if float(val) > 0:
                        actions.append(
                            CorporateActionDTO(
                                symbol=symbol.upper(),
                                exchange=exchange.upper(),
                                action_type="DIVIDEND",
                                ex_date=normalize_utc(idx.to_pydatetime()),
                                value=round(float(val), 2),
                            )
                        )
            return sorted(actions, key=lambda a: a.ex_date, reverse=True)
        except Exception:
            return []

    def fetch_snapshot(self, symbol: str, exchange: str) -> SnapshotDTO:
        y_sym = self._to_yahoo_symbol(symbol, exchange)
        monitor = get_provider_monitor()

        def _call():
            ticker = yf.Ticker(y_sym)
            return ticker.history(period="10d", interval="1d", auto_adjust=True)

        df = monitor.execute_with_retry(self.provider_name, _call)
        if df is None or df.empty:
            raise RuntimeError(f"No Yahoo Finance delayed data available for {symbol}.{exchange}")

        df = df.dropna(subset=["Open", "High", "Low", "Close"])
        if df.empty:
            raise RuntimeError(f"All returned Yahoo Finance rows had NaN OHLCV for {symbol}.{exchange}")

        last_row = df.iloc[-1]
        prev_row = df.iloc[-2] if len(df) >= 2 else last_row
        ts = normalize_utc(df.index[-1].to_pydatetime())
        last_close = float(last_row["Close"])
        prev_close = float(prev_row["Close"])
        change = round(last_close - prev_close, 2)
        change_pct = round((change / prev_close) * 100.0, 2) if prev_close else 0.0
        freshness = classify_data_freshness(
            ts, DataFreshness.DELAYED, timeframe="1d", now=datetime.now(UTC), daily_threshold_hours=96
        )
        raw_vol = last_row.get("Volume", 0)
        vol = int(raw_vol) if raw_vol is not None and not pd.isna(raw_vol) and raw_vol >= 0 else 0

        return SnapshotDTO(
            symbol=symbol.upper(),
            exchange=exchange.upper(),
            timestamp=ts,
            last_price=round(last_close, 2),
            prev_close=round(prev_close, 2),
            change=change,
            change_pct=change_pct,
            volume=vol,
            vwap=round((float(last_row["High"]) + float(last_row["Low"]) + last_close) / 3.0, 2),
            market_status=get_market_status(exchange=exchange),
            data_freshness=freshness,
            data_source=self.provider_name,
        )
