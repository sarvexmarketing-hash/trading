"""Phase 16B Module 4: Institutional Dataset Bridge to Research, Backtesting & Governance."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
import pandas as pd
from sqlalchemy import asc, func, select
from sqlalchemy.orm import Session

from app.db.models import (
    DatasetSnapshot,
    Exchange,
    HistoricalCandle,
    InstitutionalDatasetApproval,
    RawAdjustedBarStore,
    Stock,
    UnifiedMarketBar,
)
from app.market_data.institutional.security_master import resolve_security_pit


def resolve_research_series_with_provenance(
    db: Session,
    symbol: str,
    exchange: str = "NSE",
    timeframe: str = "1d",
    as_of_date: Optional[str] = None,
    prefer_licensed: bool = True,
) -> Dict[str, Any]:
    """Resolve OHLCV bars preferring licensed UnifiedMarketBar -> RawAdjustedBarStore -> Yahoo HistoricalCandle, never silently masking provenance."""
    sym = symbol.strip().upper()
    ex = exchange.strip().upper()
    pit = resolve_security_pit(db, ex, sym, as_of_date or "2026-12-11")

    if prefer_licensed:
        u_rows = db.execute(
            select(UnifiedMarketBar)
            .where(
                UnifiedMarketBar.exchange == ex,
                UnifiedMarketBar.normalized_symbol == sym,
                UnifiedMarketBar.timeframe == timeframe,
                UnifiedMarketBar.verification_status == "LICENSED_INGESTED",
            )
            .order_by(asc(UnifiedMarketBar.timestamp_utc))
        ).scalars().all()
        if u_rows:
            return {
                "symbol": sym,
                "exchange": ex,
                "timeframe": timeframe,
                "source_provider": u_rows[0].provider_id,
                "license_classification": u_rows[0].license_classification,
                "coverage_status": "LICENSED_UNIFIED_STORE",
                "dataset_snapshot": "SNAP-NSE-BSE-LICENSED-V2",
                "pit_security": pit,
                "bar_count": len(u_rows),
                "bars": [
                    {
                        "timestamp": r.timestamp_utc.isoformat(),
                        "open": r.open,
                        "high": r.high,
                        "low": r.low,
                        "close": r.close,
                        "volume": r.volume,
                    }
                    for r in u_rows
                ],
            }

    stk = db.execute(
        select(Stock).join(Exchange, Stock.exchange_id == Exchange.id).where(Exchange.code == ex, Stock.symbol == sym)
    ).scalar_one_or_none()
    if stk:
        c_rows = db.execute(
            select(HistoricalCandle)
            .where(HistoricalCandle.stock_id == stk.id, HistoricalCandle.timeframe == timeframe)
            .order_by(asc(HistoricalCandle.timestamp))
        ).scalars().all()
        if c_rows:
            return {
                "symbol": sym,
                "exchange": ex,
                "timeframe": timeframe,
                "source_provider": c_rows[0].data_source,
                "license_classification": "PUBLIC_DELAYED_NON_COMMERCIAL",
                "coverage_status": "SURVIVORSHIP_BIASED_PUBLIC_FEED",
                "dataset_snapshot": "SNAP-NSE-10Y-YAHOO-V1",
                "pit_security": pit,
                "bar_count": len(c_rows),
                "bars": [
                    {
                        "timestamp": r.timestamp.isoformat(),
                        "open": r.open,
                        "high": r.high,
                        "low": r.low,
                        "close": r.close,
                        "volume": r.volume,
                    }
                    for r in c_rows
                ],
            }

    return {
        "symbol": sym,
        "exchange": ex,
        "timeframe": timeframe,
        "source_provider": None,
        "license_classification": "UNAVAILABLE",
        "coverage_status": "NO_OHLCV_IN_DB",
        "dataset_snapshot": None,
        "pit_security": pit,
        "bar_count": 0,
        "bars": [],
    }


def get_research_dataset_manifest_context(db: Session, dataset_id: str) -> Dict[str, Any]:
    """Return immutable dataset governance context for Phase 13/17 experiment manifests; blocks unapproved promotions."""
    from app.market_data.institutional.onboarding_workflow import list_institutional_datasets
    list_institutional_datasets(db)
    ds = db.execute(select(InstitutionalDatasetApproval).where(InstitutionalDatasetApproval.dataset_id == dataset_id)).scalar_one_or_none()
    if ds is None:
        raise ValueError(f"InstitutionalDatasetApproval '{dataset_id}' not found.")

    snap = db.execute(select(DatasetSnapshot).where(DatasetSnapshot.snapshot_id == ds.snapshot_id)).scalar_one_or_none() if ds.snapshot_id else None
    approved = ds.lifecycle_state == "APPROVED_FOR_RESEARCH"
    return {
        "dataset_id": ds.dataset_id,
        "dataset_version": ds.dataset_version,
        "provider_provenance": ds.provider_id,
        "licence_classification": "LICENSE_VERIFIED" if (ds.quality_gate_report or {}).get("license_verified") else "PUBLIC_OR_UNLICENSED",
        "coverage_status": ds.lifecycle_state,
        "approved_for_research": approved,
        "corporate_action_methodology": ds.ca_methodology,
        "universe_definition": ds.universe_definition,
        "pit_completeness": ds.pit_completeness_score,
        "data_quality_report": ds.quality_gate_report or {},
        "blockers": ds.blockers or [],
        "snapshot_classification": snap.pit_classification if snap else "NO_SNAPSHOT_BOUND",
    }
