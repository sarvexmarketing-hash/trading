"""Abstract market data provider interface, data contracts, and freshness semantics."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import List, Optional


class DataFreshness(str, Enum):
    LIVE = "LIVE"                # Authorized real-time exchange feed within threshold
    DELAYED = "DELAYED"          # Delayed public feed (e.g., 15-min delayed or EOD)
    DEMO = "DEMO"                # Synthetic/seeded demonstration fixture (never presented as live)
    STALE = "STALE"              # Timestamp exceeded staleness threshold
    UNAVAILABLE = "UNAVAILABLE"  # Real provider failed; never silently replaced with DEMO


class MarketStatus(str, Enum):
    OPEN = "OPEN"
    PRE_OPEN = "PRE_OPEN"
    CLOSED = "CLOSED"
    HOLIDAY = "HOLIDAY"


SUPPORTED_TIMEFRAMES = ("1m", "5m", "15m", "30m", "1h", "1d", "1wk")


@dataclass(frozen=True)
class InstrumentSpec:
    symbol: str
    exchange: str
    name: str
    instrument_type: str  # EQUITY | INDEX
    sector: str
    industry: str
    index_membership: Optional[str] = None
    isin: Optional[str] = None
    base_price: float = 1000.0
    annual_vol: float = 0.24
    market_cap_cr: Optional[float] = None


@dataclass(frozen=True)
class CorporateActionDTO:
    symbol: str
    exchange: str
    action_type: str  # SPLIT | DIVIDEND
    ex_date: datetime
    value: float      # split ratio (e.g. 2.0 for 2:1) or dividend INR/share


@dataclass(frozen=True)
class CandleDTO:
    symbol: str
    exchange: str
    timeframe: str
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: int
    vwap: Optional[float]
    data_source: str
    adjusted_close: Optional[float] = None
    is_adjusted: bool = True


@dataclass(frozen=True)
class SnapshotDTO:
    symbol: str
    exchange: str
    timestamp: datetime
    last_price: float
    prev_close: float
    change: float
    change_pct: float
    volume: int
    vwap: Optional[float]
    market_status: MarketStatus
    data_freshness: DataFreshness
    data_source: str
    corporate_actions: List[CorporateActionDTO] = field(default_factory=list)


class MarketDataProvider(ABC):
    """Vendor-agnostic abstraction for market data ingestion."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        ...

    @property
    @abstractmethod
    def default_freshness(self) -> DataFreshness:
        ...

    @property
    def is_synthetic(self) -> bool:
        return self.default_freshness == DataFreshness.DEMO

    @abstractmethod
    def fetch_candles(
        self,
        symbol: str,
        exchange: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> List[CandleDTO]:
        ...

    @abstractmethod
    def fetch_snapshot(self, symbol: str, exchange: str) -> SnapshotDTO:
        ...

    def fetch_corporate_actions(self, symbol: str, exchange: str) -> List[CorporateActionDTO]:
        return []
