"""Phase 16B Module 3: Automated Acquisition Engine, Provider Orchestrator, Delisted Recovery & Usage Ledger."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any, Dict, List, Optional
import uuid

import pandas as pd
from sqlalchemy import asc, desc, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import (
    DataAcquisitionJob,
    DelistedRecoveryRecord,
    Exchange,
    HistoricalCandle,
    HistoricalConstituent,
    ProviderCredentialVault,
    ProviderEvaluationRecord,
    ProviderOnboardingRecord,
    ProviderUsageCostLedger,
    RawAdjustedBarStore,
    SecurityMaster,
    Stock,
    UnifiedCorporateFundamental,
    UnifiedMarketBar,
)
from app.market_data.calendar import is_market_holiday, normalize_utc
from app.market_data.institutional.credential_vault import (
    canonical_provider_id,
    list_vault_summaries,
    seed_provider_vaults,
)
from app.market_data.institutional.delisted_recovery import PRIORITY_DELISTED_AND_TRANSITIONED
from app.market_data.institutional.provider_adapters_v2 import BaseInstitutionalProvider, get_institutional_adapter
from app.market_data.institutional.raw_vault import ingest_raw_bytes
from app.market_data.institutional.security_master import KNOWN_ISIN_AND_LINEAGE, resolve_security_pit

DATASET_TYPES = (
    "NSE_EQUITIES",
    "BSE_EQUITIES",
    "HISTORICAL_OHLCV",
    "INTRADAY_CANDLES",
    "CORPORATE_ACTIONS",
    "INDEX_CONSTITUENTS",
    "DELISTED_SECURITIES",
    "FUNDAMENTALS",
)

DELISTED_RECOVERY_STATUSES = (
    "VERIFIED_COMPLETE",
    "VERIFIED_PARTIAL",
    "PROVIDER_UNAVAILABLE",
    "LICENSE_BLOCKED",
    "NOT_FOUND",
    "UNVERIFIED",
    "SURVIVORSHIP_BIASED",
)


def seed_usage_cost_ledgers(db: Session) -> List[Dict[str, Any]]:
    pricing_map = {
        "nse_data_analytics": ("INR", None, "REQUIRES_VENDOR_CONFIRMATION"),
        "bse_india": ("INR", None, "REQUIRES_VENDOR_CONFIRMATION"),
        "zerodha_kite_connect": ("INR", 500.0, "PUBLISHED_CONNECT_PLAN"),
        "truedata": ("INR", None, "REQUIRES_VENDOR_CONFIRMATION"),
        "eodhd": ("USD", 19.99, "PUBLISHED_BASE_PLAN_TIERED_TO_99_99"),
        "cmie_prowessdx": ("INR", None, "REQUIRES_VENDOR_CONFIRMATION"),
    }
    for pid, (cur, cost, pstat) in pricing_map.items():
        row = db.execute(select(ProviderUsageCostLedger).where(ProviderUsageCostLedger.provider_id == pid)).scalar_one_or_none()
        if row is None:
            db.add(
                ProviderUsageCostLedger(
                    provider_id=pid,
                    cost_currency=cur,
                    known_monthly_cost=cost,
                    pricing_status=pstat,
                )
            )
    db.commit()
    return list_usage_cost_ledgers(db)


def list_usage_cost_ledgers(db: Session) -> List[Dict[str, Any]]:
    rows = db.execute(select(ProviderUsageCostLedger).order_by(asc(ProviderUsageCostLedger.provider_id))).scalars().all()
    if not rows:
        return seed_usage_cost_ledgers(db)
    return [
        {
            "provider_id": r.provider_id,
            "requests_consumed": r.requests_consumed,
            "failed_requests": r.failed_requests,
            "rate_limit_hits": r.rate_limit_hits,
            "records_acquired": r.records_acquired,
            "known_monthly_cost": r.known_monthly_cost,
            "cost_currency": r.cost_currency,
            "pricing_status": r.pricing_status,
            "last_request_at": r.last_request_at.isoformat() if r.last_request_at else None,
        }
        for r in rows
    ]


def _increment_usage(db: Session, provider_id: str, requests: int = 1, failed: int = 0, records: int = 0, rate_hits: int = 0) -> None:
    cid = canonical_provider_id(provider_id)
    seed_usage_cost_ledgers(db)
    row = db.execute(select(ProviderUsageCostLedger).where(ProviderUsageCostLedger.provider_id == cid)).scalar_one_or_none()
    if row:
        row.requests_consumed += requests
        row.failed_requests += failed
        row.records_acquired += records
        row.rate_limit_hits += rate_hits
        row.last_request_at = datetime.now(timezone.utc)
        db.flush()


class ProviderOrchestrator:
    """Dataset-aware provider eligibility evaluation, selection, and cost/provenance orchestration."""

    @staticmethod
    def evaluate_provider_eligibility(
        db: Session,
        provider_id: str,
        dataset_type: str = "HISTORICAL_OHLCV",
        adapter_override: Optional[BaseInstitutionalProvider] = None,
    ) -> Dict[str, Any]:
        cid = canonical_provider_id(provider_id)
        seed_provider_vaults(db)
        adapter = adapter_override or get_institutional_adapter(cid, db=db)
        cov = adapter.get_data_coverage()

        cap_map = {
            "NSE_EQUITIES": "NSE" in cov.get("exchanges", []),
            "BSE_EQUITIES": "BSE" in cov.get("exchanges", []),
            "HISTORICAL_OHLCV": bool(cov.get("supports_eod")),
            "INTRADAY_CANDLES": bool(cov.get("supports_intraday")),
            "CORPORATE_ACTIONS": bool(cov.get("supports_corporate_actions")),
            "INDEX_CONSTITUENTS": bool(cov.get("supports_index_constituents")),
            "DELISTED_SECURITIES": bool(cov.get("supports_delisted")),
            "FUNDAMENTALS": bool(cov.get("supports_fundamentals")),
        }
        supported = cap_map.get(dataset_type.upper(), True)
        if not supported:
            return {
                "provider_id": cid,
                "dataset_type": dataset_type,
                "eligible": False,
                "reason_code": "NOT_SUPPORTED",
                "detail": f"{cid} does not support {dataset_type}.",
            }

        vault = db.execute(select(ProviderCredentialVault).where(ProviderCredentialVault.provider_id == cid)).scalar_one_or_none()
        if vault is None or vault.provider_state in ("NOT_CONFIGURED", "MISSING_CREDENTIALS"):
            return {
                "provider_id": cid,
                "dataset_type": dataset_type,
                "eligible": False,
                "reason_code": "MISSING_CREDENTIALS",
                "detail": vault.last_error if vault else "Provider credentials/drops not configured.",
            }

        if vault.provider_state in ("AUTHENTICATION_FAILED", "SUSPENDED"):
            return {
                "provider_id": cid,
                "dataset_type": dataset_type,
                "eligible": False,
                "reason_code": vault.provider_state,
                "detail": vault.last_error or f"Provider in state {vault.provider_state}.",
            }

        if not vault.license_approved or not vault.license_evidence_ref:
            return {
                "provider_id": cid,
                "dataset_type": dataset_type,
                "eligible": False,
                "reason_code": "LICENSE_BLOCKED",
                "detail": f"{cid} lacks documented written license approval (`license_approved=False`).",
            }

        return {
            "provider_id": cid,
            "dataset_type": dataset_type,
            "eligible": True,
            "reason_code": "INGESTION_ELIGIBLE",
            "state": vault.provider_state,
            "is_official_exchange": adapter.is_official_exchange,
        }

    @staticmethod
    def select_providers_for_dataset(db: Session, dataset_type: str) -> List[Dict[str, Any]]:
        out = []
        for pid in ("nse_data_analytics", "bse_india", "cmie_prowessdx", "eodhd", "zerodha_kite_connect", "truedata"):
            out.append(ProviderOrchestrator.evaluate_provider_eligibility(db, pid, dataset_type))
        return out


def verify_provider_connection_v2(
    db: Session,
    provider_id: str,
    adapter_override: Optional[BaseInstitutionalProvider] = None,
) -> Dict[str, Any]:
    cid = canonical_provider_id(provider_id)
    seed_provider_vaults(db)
    adapter = adapter_override or get_institutional_adapter(cid, db=db)
    vault = db.execute(select(ProviderCredentialVault).where(ProviderCredentialVault.provider_id == cid)).scalar_one()

    cfg = adapter.validate_configuration()
    if not cfg["valid"]:
        vault.provider_state = "MISSING_CREDENTIALS"
        vault.last_verified_at = datetime.now(timezone.utc)
        vault.last_error = cfg["detail"]
        _increment_usage(db, cid, requests=1, failed=1)
        db.commit()
        return {"provider_id": cid, "connected": False, "state": "MISSING_CREDENTIALS", "license_verified": vault.license_approved, "detail": cfg["detail"]}

    auth = adapter.authenticate()
    vault.last_verified_at = datetime.now(timezone.utc)
    if not auth.get("authenticated"):
        vault.provider_state = auth.get("state", "AUTHENTICATION_FAILED")
        vault.last_error = auth.get("detail")
        _increment_usage(db, cid, requests=1, failed=1)
        db.commit()
        return {"provider_id": cid, "connected": False, "state": vault.provider_state, "license_verified": vault.license_approved, "detail": auth.get("detail")}

    vault.last_error = None
    if vault.license_approved and vault.sample_validated:
        vault.provider_state = "INGESTION_ENABLED"
    elif vault.license_approved:
        vault.provider_state = "CONNECTION_VERIFIED"
    else:
        vault.provider_state = "AUTHENTICATED" if vault.provider_state in ("MISSING_CREDENTIALS", "AUTHENTICATION_FAILED", "NOT_CONFIGURED") else "LICENSE_PENDING"

    _increment_usage(db, cid, requests=1, failed=0)
    db.commit()
    return {
        "provider_id": cid,
        "connected": True,
        "state": vault.provider_state,
        "license_verified": bool(vault.license_approved),
        "detail": auth.get("detail"),
    }


def _validate_bar_integrity(bar: Dict[str, Any]) -> bool:
    try:
        o, h, l, c = float(bar["open"]), float(bar["high"]), float(bar["low"]), float(bar["close"])
        v = int(bar.get("volume", 0))
        if min(o, h, l, c) <= 0 or l > min(o, c) or h < max(o, c) or l > h or v < 0:
            return False
        d = pd.Timestamp(str(bar["bar_date"])[:10]).date()
        ex = str(bar.get("exchange", "NSE")).upper()
        if is_market_holiday(d, ex):
            return False
        return True
    except Exception:
        return False


def start_acquisition_job(
    db: Session,
    provider_id: str,
    dataset_type: str = "HISTORICAL_OHLCV",
    symbols: Optional[List[str]] = None,
    exchanges: Optional[List[str]] = None,
    timeframe: str = "1d",
    date_start: str = "2024-01-01",
    date_end: str = "2026-12-11",
    job_mode: str = "MANUAL",
    triggered_by: str = "system",
    execute_now: bool = True,
    adapter_override: Optional[BaseInstitutionalProvider] = None,
) -> Dict[str, Any]:
    """Create and optionally execute an idempotent acquisition job; blocks unauthorized/unlicensed runs cleanly."""
    cid = canonical_provider_id(provider_id)
    dtype = dataset_type.upper()
    if dtype not in DATASET_TYPES:
        raise ValueError(f"Unsupported dataset_type '{dataset_type}'.")

    # Prevent overlapping RUNNING/QUEUED jobs for same provider + dataset + timeframe
    overlap = db.execute(
        select(DataAcquisitionJob).where(
            DataAcquisitionJob.provider_id == cid,
            DataAcquisitionJob.dataset_type == dtype,
            DataAcquisitionJob.timeframe == timeframe,
            DataAcquisitionJob.status.in_(("QUEUED", "RUNNING")),
        )
    ).scalar_one_or_none()
    if overlap is not None:
        raise ValueError(f"Overlapping active acquisition job '{overlap.job_id}' already in status '{overlap.status}'.")

    job_id = f"ACQ-{uuid.uuid4().hex[:10].upper()}"
    sym_list = [s.strip().upper() for s in (symbols or ["RELIANCE", "TCS"]) if s.strip()]
    ex_list = [e.strip().upper() for e in (exchanges or ["NSE"]) if e.strip()]

    elig = ProviderOrchestrator.evaluate_provider_eligibility(db, cid, dtype, adapter_override=adapter_override)
    job = DataAcquisitionJob(
        job_id=job_id,
        provider_id=cid,
        dataset_type=dtype,
        job_mode=job_mode.upper(),
        status="QUEUED" if elig["eligible"] else "BLOCKED_UNLICENSED",
        symbols=sym_list,
        exchanges=ex_list,
        timeframe=timeframe,
        date_start=date_start,
        date_end=date_end,
        checkpoint_state={"completed_symbols": [], "pending_symbols": list(sym_list)},
        error_message=None if elig["eligible"] else elig["detail"],
        triggered_by=triggered_by,
        started_at=datetime.now(timezone.utc) if execute_now else None,
        finished_at=datetime.now(timezone.utc) if not elig["eligible"] else None,
    )
    db.add(job)
    db.commit()

    if elig["eligible"] and execute_now:
        return execute_acquisition_job(db, job_id, adapter_override=adapter_override)
    return serialize_job(job)


def execute_acquisition_job(
    db: Session,
    job_id: str,
    adapter_override: Optional[BaseInstitutionalProvider] = None,
    interrupt_after_symbols: Optional[int] = None,
) -> Dict[str, Any]:
    """Execute or resume a queued/interrupted acquisition job with SHA-256 archiving & idempotent dedup."""
    job = db.execute(select(DataAcquisitionJob).where(DataAcquisitionJob.job_id == job_id)).scalar_one_or_none()
    if job is None:
        raise ValueError(f"Acquisition job '{job_id}' not found.")
    if job.status == "CANCELLED":
        return serialize_job(job)

    elig = ProviderOrchestrator.evaluate_provider_eligibility(db, job.provider_id, job.dataset_type, adapter_override=adapter_override)
    if not elig["eligible"]:
        job.status = "BLOCKED_UNLICENSED"
        job.error_message = elig["detail"]
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
        return serialize_job(job)

    adapter = adapter_override or get_institutional_adapter(job.provider_id, db=db)
    vault = db.execute(select(ProviderCredentialVault).where(ProviderCredentialVault.provider_id == job.provider_id)).scalar_one()
    job.status = "RUNNING"
    job.started_at = job.started_at or datetime.now(timezone.utc)
    db.commit()

    checkpoint = dict(job.checkpoint_state or {})
    done_syms: List[str] = list(checkpoint.get("completed_symbols") or [])
    all_syms: List[str] = list(job.symbols or [])
    remaining = [s for s in all_syms if s not in done_syms]
    ex = (job.exchanges or ["NSE"])[0]
    lic_class = f"LICENSED_{job.provider_id.upper()}"
    freshness = "LIVE" if job.provider_id == "zerodha_kite_connect" and job.timeframe != "1d" else "DELAYED"

    processed_now = 0
    try:
        for sym in remaining:
            # Refresh job cancellation check safely
            db.refresh(job)
            if job.status == "CANCELLED":
                return serialize_job(job)

            if interrupt_after_symbols is not None and processed_now >= interrupt_after_symbols:
                job.status = "INTERRUPTED"
                job.checkpoint_state = {"completed_symbols": done_syms, "pending_symbols": [s for s in all_syms if s not in done_syms]}
                job.progress_pct = round((len(done_syms) / max(len(all_syms), 1)) * 100.0, 2)
                job.error_message = "Job safely paused at symbol checkpoint for resumption."
                db.commit()
                return serialize_job(job)

            if job.dataset_type == "FUNDAMENTALS":
                res = adapter.get_fundamentals(sym, ex)
                recs = res.get("records") or []
                job.records_discovered += len(recs)
                raw_b = json.dumps(recs, sort_keys=True, default=str).encode("utf-8")
                arch = ingest_raw_bytes(db, job.provider_id, f"{job.job_id}_{sym}_fund.json", raw_b, publication_date=job.date_end)
                if arch.get("archive_id"):
                    job.raw_archive_ids = list(job.raw_archive_ids or []) + [arch["archive_id"]]
                for f in recs:
                    db.add(
                        UnifiedCorporateFundamental(
                            provider_id=job.provider_id,
                            symbol=sym,
                            isin=f.get("isin"),
                            exchange=ex,
                            fiscal_period=str(f.get("fiscal_period") or "LATEST"),
                            metric_name=str(f["metric_name"]),
                            metric_value=float(f["metric_value"]),
                            source_ref=job.provider_id,
                            raw_archive_id=arch.get("archive_id"),
                            verification_status="LICENSED_INGESTED",
                            license_classification=lic_class,
                        )
                    )
                    job.records_acquired += 1
                _increment_usage(db, job.provider_id, requests=1, records=len(recs))
            else:
                if job.dataset_type == "INTRADAY_CANDLES" and job.timeframe != "1d":
                    res = adapter.get_intraday_data(sym, ex, job.timeframe, job.date_start, job.date_end)
                else:
                    res = adapter.get_historical_ohlcv(sym, ex, job.date_start, job.date_end)

                if res.get("status") not in ("OK", "PARTIAL"):
                    raise RuntimeError(f"Adapter error for {sym}: {res.get('status')} - {res.get('detail')}")

                recs = res.get("records") or []
                job.records_discovered += len(recs)
                arch_id = None
                if recs:
                    raw_b = json.dumps(recs, sort_keys=True, default=str).encode("utf-8")
                    arch = ingest_raw_bytes(db, job.provider_id, f"{job.job_id}_{sym}_{job.timeframe}.json", raw_b, publication_date=job.date_end)
                    arch_id = arch.get("archive_id")
                    if arch_id:
                        job.raw_archive_ids = list(job.raw_archive_ids or []) + [arch_id]

                for bar in recs:
                    if not _validate_bar_integrity(bar):
                        continue
                    ts = normalize_utc(pd.Timestamp(str(bar.get("timestamp") or bar["bar_date"])).to_pydatetime())
                    nsym = str(bar.get("symbol") or sym).upper()
                    ex_u = str(bar.get("exchange") or ex).upper()
                    exists = db.execute(
                        select(UnifiedMarketBar.id).where(
                            UnifiedMarketBar.provider_id == job.provider_id,
                            UnifiedMarketBar.exchange == ex_u,
                            UnifiedMarketBar.normalized_symbol == nsym,
                            UnifiedMarketBar.timeframe == job.timeframe,
                            UnifiedMarketBar.timestamp_utc == ts,
                        )
                    ).scalar_one_or_none()
                    if exists is not None:
                        job.records_skipped_duplicate += 1
                        continue
                    pit = resolve_security_pit(db, ex_u, nsym, str(bar["bar_date"])[:10])
                    isin_val = bar.get("isin") or (pit["isin"] if pit else None)
                    db.add(
                        UnifiedMarketBar(
                            original_source=str(bar.get("original_source") or job.provider_id),
                            provider_id=job.provider_id,
                            original_symbol=str(bar.get("original_symbol") or nsym),
                            normalized_symbol=nsym,
                            isin=isin_val,
                            exchange=ex_u,
                            timeframe=job.timeframe,
                            timestamp_utc=ts,
                            open=float(bar["open"]),
                            high=float(bar["high"]),
                            low=float(bar["low"]),
                            close=float(bar["close"]),
                            volume=int(bar.get("volume", 0)),
                            adjustment_methodology=str(bar.get("adjustment_methodology") or "UNADJUSTED_RAW"),
                            is_adjusted=bool(bar.get("is_adjusted", False)),
                            license_classification=lic_class,
                            data_freshness=freshness,
                            verification_status="LICENSED_INGESTED",
                            raw_archive_id=arch_id,
                        )
                    )
                    job.records_acquired += 1
                _increment_usage(db, job.provider_id, requests=1, records=len(recs))

            done_syms.append(sym)
            processed_now += 1
            job.checkpoint_state = {"completed_symbols": done_syms, "pending_symbols": [s for s in all_syms if s not in done_syms]}
            job.progress_pct = round((len(done_syms) / max(len(all_syms), 1)) * 100.0, 2)
            db.commit()

        job.status = "COMPLETED"
        job.progress_pct = 100.0
        job.finished_at = datetime.now(timezone.utc)
        job.error_message = None
        vault.last_sync_at = datetime.now(timezone.utc)
        vault.provider_state = "INGESTION_ENABLED"
        db.commit()
    except Exception as exc:
        job.status = "FAILED"
        job.error_message = str(exc)
        job.finished_at = datetime.now(timezone.utc)
        _increment_usage(db, job.provider_id, requests=1, failed=1)
        vault.last_error = str(exc)
        db.commit()

    return serialize_job(job)


def cancel_acquisition_job(db: Session, job_id: str) -> Dict[str, Any]:
    job = db.execute(select(DataAcquisitionJob).where(DataAcquisitionJob.job_id == job_id)).scalar_one_or_none()
    if job is None:
        raise ValueError(f"Job '{job_id}' not found.")
    if job.status in ("COMPLETED", "CANCELLED"):
        return serialize_job(job)
    job.status = "CANCELLED"
    job.finished_at = datetime.now(timezone.utc)
    job.error_message = "Cancelled by authorized operator."
    db.commit()
    return serialize_job(job)


def serialize_job(j: DataAcquisitionJob) -> Dict[str, Any]:
    return {
        "job_id": j.job_id,
        "provider_id": j.provider_id,
        "dataset_type": j.dataset_type,
        "job_mode": j.job_mode,
        "status": j.status,
        "symbols": j.symbols or [],
        "exchanges": j.exchanges or [],
        "timeframe": j.timeframe,
        "date_start": j.date_start,
        "date_end": j.date_end,
        "progress_pct": j.progress_pct,
        "records_discovered": j.records_discovered,
        "records_acquired": j.records_acquired,
        "records_skipped_duplicate": j.records_skipped_duplicate,
        "checkpoint_state": j.checkpoint_state or {},
        "celery_task_id": j.celery_task_id,
        "raw_archive_ids": j.raw_archive_ids or [],
        "error_message": j.error_message,
        "triggered_by": j.triggered_by,
        "started_at": j.started_at.isoformat() if j.started_at else None,
        "finished_at": j.finished_at.isoformat() if j.finished_at else None,
        "created_at": j.created_at.isoformat() if j.created_at else None,
    }


def list_acquisition_jobs(db: Session, limit: int = 40) -> Dict[str, Any]:
    rows = db.execute(select(DataAcquisitionJob).order_by(desc(DataAcquisitionJob.created_at)).limit(limit)).scalars().all()
    return {"total_jobs": len(rows), "jobs": [serialize_job(r) for r in rows]}


def refresh_delisted_recovery_statuses(db: Session) -> Dict[str, Any]:
    """Audit all 17 priority entities using strict recovery statuses; NEVER substitutes surviving tickers."""
    hc_map = {h.symbol: h for h in db.execute(select(HistoricalConstituent)).scalars().all()}
    sm_map = {s.primary_symbol: s for s in db.execute(select(SecurityMaster).where(SecurityMaster.exchange == "NSE")).scalars().all()}
    vaults = {v.provider_id: v for v in db.execute(select(ProviderCredentialVault)).scalars().all()}
    any_delisted_licensed = any(
        v.license_approved and pid in ("nse_data_analytics", "bse_india", "cmie_prowessdx", "eodhd")
        for pid, v in vaults.items()
    )

    rows_out: List[Dict[str, Any]] = []
    for sym in PRIORITY_DELISTED_AND_TRANSITIONED:
        hc = hc_map.get(sym)
        sm = sm_map.get(sym)
        meta = KNOWN_ISIN_AND_LINEAGE.get(sym, {})
        lifecycle = sm.status if sm else (hc.status if hc else "UNKNOWN")
        isin = sm.isin if sm else meta.get("isin")

        # Count genuinely recovered licensed bars in UnifiedMarketBar
        u_bars = db.execute(
            select(UnifiedMarketBar)
            .where(UnifiedMarketBar.normalized_symbol == sym, UnifiedMarketBar.verification_status == "LICENSED_INGESTED")
            .order_by(asc(UnifiedMarketBar.timestamp_utc))
        ).scalars().all()

        if u_bars:
            rec_status = "VERIFIED_COMPLETE" if len(u_bars) >= 500 else "VERIFIED_PARTIAL"
            src = u_bars[0].provider_id
            n_bars = len(u_bars)
            d0 = u_bars[0].timestamp_utc.date().isoformat()
            d1 = u_bars[-1].timestamp_utc.date().isoformat()
            note = f"Recovered {n_bars} licensed bars from {src} ({d0}..{d1})."
        elif not any_delisted_licensed:
            probe_bars = int(hc.bars_available) if hc else 0
            rec_status = "SURVIVORSHIP_BIASED" if probe_bars > 0 else "LICENSE_BLOCKED"
            src = "yahoo_finance_delayed_probe" if probe_bars > 0 else None
            n_bars = 0
            d0 = d1 = None
            note = (
                f"Public Yahoo tail ({probe_bars} probe bars) without official suspension/delisting Bhavcopy; classified SURVIVORSHIP_BIASED."
                if probe_bars > 0
                else "Zero recovered bars; NSE Bhavcopy / CMIE Prowessdx / EODHD license required (survivor ticker substitution prohibited)."
            )
        else:
            rec_status = "NOT_FOUND"
            src = None
            n_bars = 0
            d0 = d1 = None
            note = "Licensed provider queried; zero records returned for dead/transitioned entity."

        existing = db.execute(select(DelistedRecoveryRecord).where(DelistedRecoveryRecord.symbol == sym)).scalar_one_or_none()
        vals = {
            "symbol": sym,
            "isin": isin,
            "exchange": "NSE",
            "lifecycle_status": lifecycle,
            "recovery_status": rec_status,
            "source_provider": src,
            "recovered_bars_count": n_bars,
            "recovered_date_start": d0,
            "recovered_date_end": d1,
            "survivor_substitution_prohibited": True,
            "notes": note,
        }
        if existing is None:
            db.add(DelistedRecoveryRecord(**vals))
        else:
            for k, v in vals.items():
                setattr(existing, k, v)
        rows_out.append(vals)

    db.commit()
    counts: Dict[str, int] = {}
    for r in rows_out:
        counts[r["recovery_status"]] = counts.get(r["recovery_status"], 0) + 1
    return {"total_priority_entities": len(rows_out), "status_counts": counts, "entities": rows_out}
