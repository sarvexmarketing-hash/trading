"""Authorized CSV / NSE Bhavcopy local file ingestion provider."""

from datetime import datetime
from pathlib import Path
from typing import List

import pandas as pd

from app.market_data.base import (
    CandleDTO,
    DataFreshness,
    MarketDataProvider,
    SnapshotDTO,
)
from app.market_data.calendar import UTC, classify_data_freshness, get_market_status, normalize_utc


class NseCsvProvider(MarketDataProvider):
    def __init__(self, data_dir: str = "./data/bhavcopy") -> None:
        self.data_dir = Path(data_dir)

    @property
    def provider_name(self) -> str:
        return "nse_authorized_csv"

    @property
    def default_freshness(self) -> DataFreshness:
        return DataFreshness.DELAYED

    def fetch_candles(
        self,
        symbol: str,
        exchange: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> List[CandleDTO]:
        csv_path = self.data_dir / f"{exchange.upper()}_{symbol.upper()}_{timeframe}.csv"
        if not csv_path.exists():
            return []

        df = pd.read_csv(csv_path)
        required = {"timestamp", "open", "high", "low", "close", "volume"}
        if not required.issubset({c.lower() for c in df.columns}):
            raise ValueError(f"CSV {csv_path} missing required OHLCV columns")

        df.columns = [c.lower() for c in df.columns]
        start_utc = normalize_utc(start)
        end_utc = normalize_utc(end)
        candles: List[CandleDTO] = []

        for _, row in df.iterrows():
            ts = normalize_utc(pd.to_datetime(row["timestamp"]).to_pydatetime())
            if ts < start_utc or ts > end_utc:
                continue
            h, l, c = float(row["high"]), float(row["low"]), float(row["close"])
            candles.append(
                CandleDTO(
                    symbol=symbol.upper(),
                    exchange=exchange.upper(),
                    timeframe=timeframe,
                    timestamp=ts,
                    open=float(row["open"]),
                    high=h,
                    low=l,
                    close=c,
                    volume=int(row["volume"]),
                    vwap=float(row["vwap"]) if "vwap" in df.columns and pd.notna(row["vwap"]) else (h + l + c) / 3.0,
                    data_source=self.provider_name,
                    adjusted_close=float(row["adjusted_close"]) if "adjusted_close" in df.columns and pd.notna(row["adjusted_close"]) else c,
                    is_adjusted=True,
                )
            )
        return candles

    def fetch_snapshot(self, symbol: str, exchange: str) -> SnapshotDTO:
        end = datetime.now(UTC)
        start = datetime(2000, 1, 1, tzinfo=UTC)
        candles = self.fetch_candles(symbol, exchange, "1d", start, end)
        if not candles:
            raise FileNotFoundError(f"No CSV data found for {symbol}.{exchange}")
        last = candles[-1]
        prev = candles[-2] if len(candles) >= 2 else last
        change = round(last.close - prev.close, 2)
        change_pct = round((change / prev.close) * 100.0, 2) if prev.close else 0.0
        freshness = classify_data_freshness(last.timestamp, DataFreshness.DELAYED, timeframe="1d", now=end)
        return SnapshotDTO(
            symbol=symbol.upper(),
            exchange=exchange.upper(),
            timestamp=last.timestamp,
            last_price=last.close,
            prev_close=prev.close,
            change=change,
            change_pct=change_pct,
            volume=last.volume,
            vwap=last.vwap,
            market_status=get_market_status(exchange=exchange),
            data_freshness=freshness,
            data_source=self.provider_name,
        )
