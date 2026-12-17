"""Phase 14 Module 1: Exchange & Vendor Source Abstractions and Licensing Register."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import HistoricalCandle, MarketDataSourceRegistry


@dataclass(frozen=True)
class SourceMetadataSpec:
    source_id: str
    source_name: str
    source_type: str
    licensing_status: str
    redistribution_allowed: bool
    is_official_exchange: bool
    schema_version: str
    required_columns: Set[str]
    notes: str


class InstitutionalDataSourceAdapter(ABC):
    """Strict vendor/exchange abstraction for immutable raw historical market ingestion."""

    @property
    @abstractmethod
    def spec(self) -> SourceMetadataSpec:
        ...

    @abstractmethod
    def locate_local_files(self, raw_dir: Path) -> List[Path]:
        ...


class NseBhavcopyArchiveAdapter(InstitutionalDataSourceAdapter):
    @property
    def spec(self) -> SourceMetadataSpec:
        return SourceMetadataSpec(
            source_id="nse_cm_bhavcopy_official",
            source_name="NSE Cash Market Official Historical Bhavcopy (UDiFF / Legacy CM)",
            source_type="NSE_BHAVCOPY",
            licensing_status="UNCONFIGURED_REQUIRES_LICENSE",
            redistribution_allowed=False,
            is_official_exchange=True,
            schema_version="nse_udiff_v2",
            required_columns={"symbol", "isin", "open", "high", "low", "close", "volume", "trade_date"},
            notes="Requires authorized NSE historical archive drop (CM UDiFF / legacy Bhavcopy CSVs). Never substituted with unverified feeds.",
        )

    def locate_local_files(self, raw_dir: Path) -> List[Path]:
        return sorted(raw_dir.glob("nse_bhavcopy_*.csv"))


class BseBhavcopyArchiveAdapter(InstitutionalDataSourceAdapter):
    @property
    def spec(self) -> SourceMetadataSpec:
        return SourceMetadataSpec(
            source_id="bse_eq_bhavcopy_official",
            source_name="BSE Equity Official Historical Bhavcopy",
            source_type="BSE_BHAVCOPY",
            licensing_status="UNCONFIGURED_REQUIRES_LICENSE",
            redistribution_allowed=False,
            is_official_exchange=True,
            schema_version="bse_bhav_v1",
            required_columns={"sc_code", "symbol", "isin", "open", "high", "low", "close", "volume", "trade_date"},
            notes="BSE historical cash equity archives unconfigured; BSE cash equities remain explicitly UNVERIFIED until licensed files arrive.",
        )

    def locate_local_files(self, raw_dir: Path) -> List[Path]:
        return sorted(raw_dir.glob("bse_bhavcopy_*.csv"))


class HistoricalIndexConstituentAdapter(InstitutionalDataSourceAdapter):
    @property
    def spec(self) -> SourceMetadataSpec:
        return SourceMetadataSpec(
            source_id="nse_indices_pit_constituents",
            source_name="NSE Indices / Asia Index Historical Constituent Snapshots",
            source_type="INDEX_CONSTITUENTS",
            licensing_status="UNCONFIGURED_REQUIRES_LICENSE",
            redistribution_allowed=False,
            is_official_exchange=True,
            schema_version="idx_pit_v1",
            required_columns={"index_code", "symbol", "isin", "effective_from", "effective_to"},
            notes="Monthly/quarterly historical NIFTY 50/100/200/500 & sector membership requires NSE Indices license.",
        )

    def locate_local_files(self, raw_dir: Path) -> List[Path]:
        return sorted(raw_dir.glob("index_constituents_*.csv"))


class CorporateActionArchiveAdapter(InstitutionalDataSourceAdapter):
    @property
    def spec(self) -> SourceMetadataSpec:
        return SourceMetadataSpec(
            source_id="nse_bse_corporate_actions",
            source_name="NSE/BSE Official Corporate Actions (Splits, Bonuses, Dividends, Mergers, Rights)",
            source_type="CORPORATE_ACTIONS",
            licensing_status="LOCAL_ARCHIVE_UNVERIFIED",
            redistribution_allowed=False,
            is_official_exchange=True,
            schema_version="ca_v1",
            required_columns={"exchange", "symbol", "action_type", "ex_date", "ratio_or_amount"},
            notes="Tracks exchange ex-date actions locally for point-in-time factor verification without double-adjusting Yahoo data.",
        )

    def locate_local_files(self, raw_dir: Path) -> List[Path]:
        return sorted(raw_dir.glob("corporate_actions_*.csv"))


class SecurityMasterIsinAdapter(InstitutionalDataSourceAdapter):
    @property
    def spec(self) -> SourceMetadataSpec:
        return SourceMetadataSpec(
            source_id="nsdl_cdsl_exchange_security_master",
            source_name="NSE/BSE & NSDL/CDSL ISIN Security Master Registry",
            source_type="SECURITY_MASTER",
            licensing_status="LOCAL_ARCHIVE_UNVERIFIED",
            redistribution_allowed=False,
            is_official_exchange=True,
            schema_version="sec_master_v1",
            required_columns={"isin", "exchange", "symbol", "company_name", "status"},
            notes="Anchors permanent ISIN identity and historical symbol renames/mergers across Indian exchanges.",
        )

    def locate_local_files(self, raw_dir: Path) -> List[Path]:
        return sorted(raw_dir.glob("security_master_*.csv"))


class DelistedSecurityAdapter(InstitutionalDataSourceAdapter):
    @property
    def spec(self) -> SourceMetadataSpec:
        return SourceMetadataSpec(
            source_id="nse_bse_delisted_securities",
            source_name="NSE/BSE Delisted, IBC-Extinguished & Suspended Securities Archive",
            source_type="DELISTED_REGISTRY",
            licensing_status="LOCAL_ARCHIVE_UNVERIFIED",
            redistribution_allowed=False,
            is_official_exchange=True,
            schema_version="delisted_v1",
            required_columns={"exchange", "symbol", "status", "effective_to"},
            notes="Tracks delisted entities (DHFL, RCOM, RELCAPITAL, JETAIRWAYS) whose pre-delisting OHLCV requires licensed Bhavcopy.",
        )

    def locate_local_files(self, raw_dir: Path) -> List[Path]:
        return sorted(raw_dir.glob("delisted_*.csv"))


ALL_INSTITUTIONAL_ADAPTERS: List[InstitutionalDataSourceAdapter] = [
    NseBhavcopyArchiveAdapter(),
    BseBhavcopyArchiveAdapter(),
    HistoricalIndexConstituentAdapter(),
    CorporateActionArchiveAdapter(),
    SecurityMasterIsinAdapter(),
    DelistedSecurityAdapter(),
]


def seed_institutional_source_registry(db: Session) -> List[Dict[str, Any]]:
    """Persist truthful source licensing, official status & actual DB date coverage."""
    yf_agg = db.execute(
        select(
            func.count(HistoricalCandle.timestamp),
            func.min(HistoricalCandle.timestamp),
            func.max(HistoricalCandle.timestamp),
        ).where(HistoricalCandle.data_source == "yahoo_finance_delayed", HistoricalCandle.timeframe == "1d")
    ).one()
    yf_cnt = int(yf_agg[0] or 0)
    yf_start = yf_agg[1].date().isoformat() if yf_agg[1] else None
    yf_end = yf_agg[2].date().isoformat() if yf_agg[2] else None

    entries: List[Dict[str, Any]] = [
        {
            "source_id": "yahoo_finance_delayed",
            "source_name": "Yahoo Finance Public Delayed OHLCV Feed (.NS / ^NSEI / ^CRSLDX)",
            "source_type": "PUBLIC_DELAYED_FEED",
            "licensing_status": "PUBLIC_DELAYED_NON_COMMERCIAL",
            "redistribution_allowed": False,
            "is_official_exchange": False,
            "schema_version": "yfinance_1d_adj_v1",
            "coverage_start": yf_start,
            "coverage_end": yf_end,
            "ingestion_status": "DELAYED_ONLY" if yf_cnt > 0 else "UNAVAILABLE",
            "notes": (
                f"Active research feed holding {yf_cnt} 1d bars ({yf_start}..{yf_end}). "
                "NOT an official exchange feed; lacks delisted/merged tickers and L2 spreads; redistribution prohibited."
            ),
        }
    ]

    for ad in ALL_INSTITUTIONAL_ADAPTERS:
        sp = ad.spec
        entries.append(
            {
                "source_id": sp.source_id,
                "source_name": sp.source_name,
                "source_type": sp.source_type,
                "licensing_status": sp.licensing_status,
                "redistribution_allowed": sp.redistribution_allowed,
                "is_official_exchange": sp.is_official_exchange,
                "schema_version": sp.schema_version,
                "coverage_start": None,
                "coverage_end": None,
                "ingestion_status": "UNCONFIGURED" if sp.licensing_status == "UNCONFIGURED_REQUIRES_LICENSE" else "ACTIVE",
                "notes": sp.notes,
            }
        )

    for item in entries:
        existing = db.execute(select(MarketDataSourceRegistry).where(MarketDataSourceRegistry.source_id == item["source_id"])).scalar_one_or_none()
        if existing is None:
            db.add(MarketDataSourceRegistry(**item))
        else:
            for k, v in item.items():
                setattr(existing, k, v)
    db.commit()
    return entries
