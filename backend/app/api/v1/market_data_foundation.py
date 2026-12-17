"""Phase 14 Institutional Indian Market Data Infrastructure REST API Endpoints."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import asc, desc, func, select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.config import get_settings
from app.db.models import (
    CorporateActionLedger,
    DataAcquisitionJob,
    DataReconciliationIssue,
    DatasetSnapshot,
    DelistedRecoveryRecord,
    HistoricalCandle,
    HistoricalIndexMembership,
    MarketDataSourceRegistry,
    MultiSourceReconciliationRecord,
    ProviderCredentialVault,
    ProviderOnboardingRecord,
    ProviderRequestLog,
    RawAdjustedBarStore,
    RawDataArchiveRecord,
    SecurityMaster,
    SnapshotAcquisitionBlocker,
    UnifiedCorporateFundamental,
    UnifiedMarketBar,
    User,
)
from app.db.session import get_db
from app.market_data.institutional.acquisition_engine import (
    cancel_acquisition_job,
    execute_acquisition_job,
    list_acquisition_jobs,
    list_usage_cost_ledgers,
    ProviderOrchestrator,
    refresh_delisted_recovery_statuses,
    serialize_job,
    start_acquisition_job,
    verify_provider_connection_v2,
)
from app.market_data.institutional.credential_vault import (
    approve_provider_license,
    canonical_provider_id,
    configure_provider_credentials,
    delete_provider_credentials,
    list_vault_summaries,
    seed_provider_vaults,
)
from app.market_data.institutional.onboarding_workflow import (
    approve_or_reject_dataset,
    approve_provider_license_stage5,
    build_kite_oauth_login_url,
    get_dataset_readiness_detail,
    get_onboarding_audit_logs,
    get_onboarding_providers_overview,
    get_provider_onboarding_detail,
    get_provider_requirements,
    list_institutional_datasets,
    list_license_evidences,
    submit_license_evidence,
    verify_provider_connection_stage4,
)
from app.market_data.institutional.coverage_benchmark import (
    list_coverage_benchmarks,
    run_provider_coverage_benchmark,
)
from app.market_data.institutional.delisted_recovery import (
    build_delisted_recovery_report,
    evaluate_v2_snapshot_readiness,
)
from app.market_data.institutional.licensed_adapters import (
    get_all_licensed_adapters,
    record_provider_request,
    sync_provider_onboarding_status,
)
from app.market_data.institutional.multi_source_reconciliation import run_db_multi_source_check
from app.market_data.institutional.procurement_registry import (
    list_procurement_records,
    seed_default_procurement_records,
    upsert_procurement_record,
)
from app.market_data.institutional.provider_adapters_v2 import get_all_v2_adapters, get_institutional_adapter
from app.market_data.institutional.provider_comparison import (
    build_provider_comparison_report,
    sync_provider_evaluations,
)
from app.market_data.institutional.sample_validation import (
    list_sample_validations,
    validate_sample_payload,
)
from app.tasks.jobs import dispatch_acquisition_background
from app.market_data.institutional.multi_source_reconciliation import run_db_multi_source_check
from app.market_data.institutional.raw_vault import verify_raw_archive_checksum
from app.market_data.institutional.reconciliation import run_data_reconciliation
from app.market_data.institutional.security_master import resolve_security_pit

router = APIRouter(prefix="/data-foundation", tags=["Institutional Market Data Foundation"])


@router.get("/sources")
def list_registered_sources(db: Session = Depends(get_db)):
    rows = db.execute(select(MarketDataSourceRegistry).order_by(asc(MarketDataSourceRegistry.source_id))).scalars().all()
    return {
        "total_sources": len(rows),
        "sources": [
            {
                "source_id": r.source_id,
                "source_name": r.source_name,
                "source_type": r.source_type,
                "licensing_status": r.licensing_status,
                "redistribution_allowed": r.redistribution_allowed,
                "is_official_exchange": r.is_official_exchange,
                "schema_version": r.schema_version,
                "coverage_start": r.coverage_start,
                "coverage_end": r.coverage_end,
                "ingestion_status": r.ingestion_status,
                "notes": r.notes,
            }
            for r in rows
        ],
    }


@router.get("/archives")
def list_raw_archives(db: Session = Depends(get_db)):
    rows = db.execute(select(RawDataArchiveRecord).order_by(desc(RawDataArchiveRecord.created_at))).scalars().all()
    return {
        "total_archives": len(rows),
        "archives": [
            {
                "archive_id": r.archive_id,
                "source_id": r.source_id,
                "original_filename": r.original_filename,
                "storage_uri": r.storage_uri,
                "sha256_checksum": r.sha256_checksum,
                "byte_size": r.byte_size,
                "download_timestamp": r.download_timestamp.isoformat(),
                "publication_date": r.publication_date,
                "schema_version": r.schema_version,
                "ingestion_status": r.ingestion_status,
                "reprocessed_count": r.reprocessed_count,
                "validation_notes": r.validation_notes,
            }
            for r in rows
        ],
    }


@router.post("/archives/{archive_id}/verify")
def verify_archive(
    archive_id: str,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    try:
        res = verify_raw_archive_checksum(db, archive_id)
        return {"verified_by": user.email, **res}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/security-master")
def list_security_master(db: Session = Depends(get_db)):
    rows = db.execute(select(SecurityMaster).order_by(asc(SecurityMaster.exchange), asc(SecurityMaster.primary_symbol))).scalars().all()
    return {
        "total_securities": len(rows),
        "with_isin": sum(1 for r in rows if r.isin),
        "securities": [
            {
                "id": str(r.id),
                "isin": r.isin,
                "exchange": r.exchange,
                "primary_symbol": r.primary_symbol,
                "company_name": r.company_name,
                "sector": r.sector,
                "historical_symbols": r.historical_symbols,
                "listing_date": r.listing_date,
                "delisting_date": r.delisting_date,
                "status": r.status,
                "verification_status": r.verification_status,
                "notes": r.notes,
            }
            for r in rows
        ],
    }


@router.get("/security-master/resolve")
def resolve_symbol_endpoint(
    exchange: str = Query(default="NSE"),
    symbol: str = Query(..., min_length=1),
    as_of_date: str = Query(..., min_length=8),
    db: Session = Depends(get_db),
):
    resolved = resolve_security_pit(db, exchange=exchange, symbol=symbol, as_of_date=as_of_date)
    if resolved is None:
        return {"resolved": False, "exchange": exchange.upper(), "symbol": symbol.upper(), "as_of_date": as_of_date, "security": None}
    return {"resolved": True, "security": resolved}


@router.get("/constituents")
def list_historical_constituents(
    index_code: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = select(HistoricalIndexMembership).order_by(asc(HistoricalIndexMembership.index_code), asc(HistoricalIndexMembership.symbol))
    if index_code:
        stmt = stmt.where(HistoricalIndexMembership.index_code == index_code.upper())
    rows = db.execute(stmt).scalars().all()
    return {
        "total_memberships": len(rows),
        "memberships": [
            {
                "index_code": r.index_code,
                "symbol": r.symbol,
                "isin": r.isin,
                "effective_from": r.effective_from,
                "effective_to": r.effective_to,
                "source_ref": r.source_ref,
                "verification_status": r.verification_status,
                "notes": r.notes,
            }
            for r in rows
        ],
    }


@router.get("/corporate-actions")
def list_corporate_actions(db: Session = Depends(get_db)):
    rows = db.execute(select(CorporateActionLedger).order_by(desc(CorporateActionLedger.ex_date))).scalars().all()
    return {
        "total_actions": len(rows),
        "corporate_actions": [
            {
                "exchange": r.exchange,
                "symbol": r.symbol,
                "isin": r.isin,
                "action_type": r.action_type,
                "ex_date": r.ex_date,
                "ratio_or_amount": r.ratio_or_amount,
                "price_adjustment_factor": r.price_adjustment_factor,
                "volume_adjustment_factor": r.volume_adjustment_factor,
                "source_already_adjusted": r.source_already_adjusted,
                "verification_status": r.verification_status,
                "notes": r.notes,
            }
            for r in rows
        ],
    }


@router.get("/bars/{symbol}")
def get_dual_raw_adjusted_bars(symbol: str, db: Session = Depends(get_db)):
    rows = db.execute(
        select(RawAdjustedBarStore).where(RawAdjustedBarStore.symbol == symbol.upper()).order_by(asc(RawAdjustedBarStore.bar_date))
    ).scalars().all()
    return {
        "symbol": symbol.upper(),
        "bars_count": len(rows),
        "bars": [
            {
                "bar_date": r.bar_date,
                "raw_open": r.raw_open,
                "raw_close": r.raw_close,
                "raw_volume": r.raw_volume,
                "adj_open": r.adj_open,
                "adj_close": r.adj_close,
                "adj_volume": r.adj_volume,
                "cumulative_factor": r.cumulative_factor,
                "adjustment_version": r.adjustment_version,
                "source_id": r.source_id,
            }
            for r in rows
        ],
    }


@router.get("/snapshots")
def list_dataset_snapshots(db: Session = Depends(get_db)):
    rows = db.execute(select(DatasetSnapshot).order_by(desc(DatasetSnapshot.created_at))).scalars().all()
    return {
        "total_snapshots": len(rows),
        "snapshots": [
            {
                "snapshot_id": r.snapshot_id,
                "name": r.name,
                "security_universe_version": r.security_universe_version,
                "corporate_action_version": r.corporate_action_version,
                "constituent_version": r.constituent_version,
                "included_securities_count": len(r.included_security_ids or []),
                "date_start": r.date_start,
                "date_end": r.date_end,
                "source_checksums": r.source_checksums,
                "missing_data_report": r.missing_data_report,
                "completeness_score": r.completeness_score,
                "pit_classification": r.pit_classification,
                "frozen_hash": r.frozen_hash,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.get("/snapshots/v2-status")
def get_v2_snapshot_status(db: Session = Depends(get_db)):
    return evaluate_v2_snapshot_readiness(db)


@router.get("/snapshots/{snapshot_id}")
def get_snapshot_detail(snapshot_id: str, db: Session = Depends(get_db)):
    r = db.execute(select(DatasetSnapshot).where(DatasetSnapshot.snapshot_id == snapshot_id)).scalar_one_or_none()
    if r is None:
        raise HTTPException(status_code=404, detail="DatasetSnapshot not found.")
    return {
        "snapshot_id": r.snapshot_id,
        "name": r.name,
        "security_universe_version": r.security_universe_version,
        "corporate_action_version": r.corporate_action_version,
        "constituent_version": r.constituent_version,
        "included_security_ids": r.included_security_ids,
        "date_start": r.date_start,
        "date_end": r.date_end,
        "source_checksums": r.source_checksums,
        "missing_data_report": r.missing_data_report,
        "completeness_score": r.completeness_score,
        "pit_classification": r.pit_classification,
        "frozen_hash": r.frozen_hash,
        "created_at": r.created_at.isoformat(),
    }


@router.get("/reconciliation")
def get_reconciliation_issues(limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)):
    rows = db.execute(select(DataReconciliationIssue).order_by(desc(DataReconciliationIssue.created_at)).limit(limit)).scalars().all()
    latest_run = rows[0].reconciliation_run_id if rows else None
    cur_rows = [r for r in rows if r.reconciliation_run_id == latest_run] if latest_run else []
    sev_counts = {}
    for r in cur_rows:
        sev_counts[r.severity] = sev_counts.get(r.severity, 0) + 1
    return {
        "reconciliation_run_id": latest_run,
        "total_issues": len(cur_rows),
        "severity_counts": sev_counts,
        "issues": [
            {
                "id": str(r.id),
                "severity": r.severity,
                "category": r.category,
                "exchange": r.exchange,
                "symbol": r.symbol,
                "bar_date": r.bar_date,
                "original_values": r.original_values,
                "proposed_action": r.proposed_action,
                "auto_corrected": r.auto_corrected,
                "details": r.details,
            }
            for r in cur_rows
        ],
    }


@router.post("/reconciliation/run")
def trigger_reconciliation(
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    single = run_data_reconciliation(db)
    multi = run_db_multi_source_check(db)
    return {"triggered_by": user.email, **single, "multi_source": multi}


@router.get("/coverage-summary")
def get_coverage_summary(db: Session = Depends(get_db)):
    settings = get_settings()
    sources = list_registered_sources(db)["sources"]
    sec = list_security_master(db)
    const = list_historical_constituents(index_code=None, db=db)["memberships"]
    cas = list_corporate_actions(db=db)["corporate_actions"]
    snaps = list_dataset_snapshots(db=db)["snapshots"]
    rec = get_reconciliation_issues(limit=100, db=db)
    archives = list_raw_archives(db)["archives"]

    by_exchange = {}
    for s in sec["securities"]:
        ex = s["exchange"]
        st = s["status"]
        d = by_exchange.setdefault(ex, {"total": 0, "active": 0, "delisted_or_merged": 0, "with_isin": 0})
        d["total"] += 1
        if st == "ACTIVE":
            d["active"] += 1
        else:
            d["delisted_or_merged"] += 1
        if s["isin"]:
            d["with_isin"] += 1

    const_by_idx = {}
    for c in const:
        idx = c["index_code"]
        vst = c["verification_status"]
        bucket = const_by_idx.setdefault(idx, {"total": 0, "statuses": {}})
        bucket["total"] += 1
        bucket["statuses"][vst] = bucket["statuses"].get(vst, 0) + 1

    return {
        "allow_live_execution": settings.ALLOW_LIVE_EXECUTION,
        "exchange_coverage": by_exchange,
        "security_coverage": {"total": sec["total_securities"], "with_isin": sec["with_isin"]},
        "index_constituent_coverage": const_by_idx,
        "corporate_action_coverage": {"total_actions": len(cas), "actions": cas},
        "sources": sources,
        "archives": archives,
        "snapshots": snaps,
        "reconciliation": rec,
        "onboarding": list_provider_onboarding(db=db),
        "delisted_recovery": get_delisted_recovery(db=db),
        "multi_source_reconciliation": list_multi_source_reconciliation(limit=50, db=db),
        "v2_readiness": get_v2_snapshot_status(db=db),
        "provider_comparison": build_provider_comparison_report(db),
        "procurement": list_procurement_records(db),
        "coverage_benchmark": list_coverage_benchmarks(db),
        "sample_validation": list_sample_validations(db),
        "adapter_capabilities": [ad.get_capability_profile() for ad in get_all_licensed_adapters()],
        "phase16b": {
            "providers": list_providers_v2(db=db)["providers"],
            "acquisition_jobs": list_acquisition_jobs(db, limit=25),
            "usage_costs": list_usage_cost_ledgers(db),
            "delisted_recovery_v2": _get_or_seed_delisted_v2(db),
            "readiness": get_institutional_readiness(db=db),
            "unified_counts": _unified_store_counts(db),
        },
        "phase17a": {
            "onboarding_providers": get_onboarding_providers_overview(db)["providers"],
            "license_evidences": list_license_evidences(db),
            "datasets": list_institutional_datasets(db),
            "audit_logs": get_onboarding_audit_logs(db, limit=60),
        },
    }


@router.get("/providers/onboarding")
def list_provider_onboarding(db: Session = Depends(get_db)):
    providers = db.execute(select(ProviderOnboardingRecord).order_by(asc(ProviderOnboardingRecord.provider_id))).scalars().all()
    logs = db.execute(select(ProviderRequestLog).order_by(desc(ProviderRequestLog.created_at)).limit(40)).scalars().all()
    return {
        "total_providers": len(providers),
        "licensed_connected": sum(1 for p in providers if p.license_verified and p.connection_status == "CONNECTED"),
        "providers": [
            {
                "provider_id": p.provider_id,
                "provider_name": p.provider_name,
                "category": p.category,
                "licensing_status": p.licensing_status,
                "credentials_configured": p.credentials_configured,
                "license_verified": p.license_verified,
                "connection_status": p.connection_status,
                "supported_granularity": p.supported_granularity,
                "delisted_supported": p.delisted_supported,
                "rate_limit_rpm": p.rate_limit_rpm,
                "last_checked_at": p.last_checked_at.isoformat() if p.last_checked_at else None,
                "notes": p.notes,
            }
            for p in providers
        ],
        "request_logs": [
            {
                "request_id": l.request_id,
                "provider_id": l.provider_id,
                "endpoint_or_interface": l.endpoint_or_interface,
                "symbol": l.symbol,
                "status_code": l.status_code,
                "outcome": l.outcome,
                "records_returned": l.records_returned,
                "checksum_sha256": l.checksum_sha256,
                "latency_ms": l.latency_ms,
                "error_detail": l.error_detail,
                "created_at": l.created_at.isoformat(),
            }
            for l in logs
        ],
    }


@router.post("/providers/{provider_id}/verify-connection")
def verify_provider_connection(
    provider_id: str,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    adapters = {a.metadata.provider_id: a for a in get_all_licensed_adapters()}
    ad = adapters.get(provider_id)
    if ad is None:
        raise HTTPException(status_code=404, detail=f"Licensed provider '{provider_id}' not found.")

    ok, conn_status, detail = ad.check_credentials_and_license()
    status_code = 200 if ok and conn_status == "CONNECTED" else (401 if conn_status == "AUTH_FAILED" else (403 if conn_status == "LICENSE_UNVERIFIED" else 503))
    outcome = "SUCCESS" if status_code == 200 else ("AUTH_ERROR" if status_code == 401 else ("LICENSE_ERROR" if status_code == 403 else "BLOCKED_MISSING_CREDS"))
    log = record_provider_request(db, provider_id=provider_id, interface="verify_connection", symbol=None, status_code=status_code, outcome=outcome, error_detail=detail if status_code != 200 else None)
    sync_provider_onboarding_status(db)
    return {"checked_by": user.email, "provider_id": provider_id, "ready": status_code == 200, "connection_status": conn_status, "detail": detail, "request_log": log}


@router.get("/delisted-recovery")
def get_delisted_recovery(db: Session = Depends(get_db)):
    return build_delisted_recovery_report(db)


@router.get("/multi-source-reconciliation")
def list_multi_source_reconciliation(limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db)):
    rows = db.execute(select(MultiSourceReconciliationRecord).order_by(desc(MultiSourceReconciliationRecord.created_at)).limit(limit)).scalars().all()
    latest = rows[0].recon_run_id if rows else None
    cur = [r for r in rows if r.recon_run_id == latest] if latest else []
    return {
        "recon_run_id": latest,
        "total_discrepancies": len(cur),
        "discrepancies": [
            {
                "id": str(r.id),
                "symbol": r.symbol,
                "exchange": r.exchange,
                "bar_date": r.bar_date,
                "provider_a": r.provider_a,
                "provider_b": r.provider_b,
                "discrepancy_type": r.discrepancy_type,
                "severity": r.severity,
                "provider_a_values": r.provider_a_values,
                "provider_b_values": r.provider_b_values,
                "tolerance_breached": r.tolerance_breached,
                "reconciliation_decision": r.reconciliation_decision,
                "notes": r.notes,
            }
            for r in cur
        ],
    }


@router.post("/multi-source-reconciliation/run")
def trigger_multi_source_reconciliation(
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    res = run_db_multi_source_check(db)
    return {"triggered_by": user.email, **res}


# =====================================================================
# PHASE 16A: EVALUATION, PROCUREMENT, COVERAGE BENCHMARK & SAMPLE VALIDATION
# =====================================================================

class ProcurementUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    procurement_code: Optional[str] = None
    provider_id: str = Field(..., min_length=2, max_length=64)
    provider_name: str = Field(..., min_length=2, max_length=160)
    contact_status: str = "NOT_CONTACTED"
    inquiry_date: Optional[str] = None
    requested_products: List[str] = Field(default_factory=list)
    requested_historical_period: str = "2010-01-01 to present"
    requested_exchanges: List[str] = Field(default_factory=lambda: ["NSE"])
    requested_sample: bool = False
    quotation_received: bool = False
    cost_currency: str = "INR"
    one_time_cost: Optional[float] = Field(default=None, ge=0.0)
    monthly_recurring_cost: Optional[float] = Field(default=None, ge=0.0)
    annual_cost: Optional[float] = Field(default=None, ge=0.0)
    taxes: Optional[str] = None
    additional_charges: Optional[str] = None
    contract_duration: Optional[str] = None
    usage_rights: Optional[str] = None
    retention_terms: Optional[str] = None
    renewal_terms: Optional[str] = None
    approval_status: str = "AWAITING_OWNER_DECISION"
    notes: Optional[str] = None


class CoverageBenchmarkRequest(BaseModel):
    provider_id: str = Field(default="yahoo_finance_delayed", min_length=2, max_length=64)


class SampleValidationRequest(BaseModel):
    provider_id: str = Field(..., min_length=2, max_length=64)
    filename: str = Field(..., min_length=3, max_length=160)
    content: str = Field(..., min_length=5)
    acquisition_date: str = Field(..., min_length=8, max_length=32)
    license_or_sample_authorization: str = Field(..., min_length=3, max_length=200)
    schema_name: str = Field(..., min_length=3, max_length=64)
    expected_exchange: str = Field(default="NSE", min_length=3, max_length=8)


@router.get("/providers/evaluation")
def get_provider_evaluations(db: Session = Depends(get_db)):
    return build_provider_comparison_report(db)


@router.get("/providers/comparison")
def get_provider_comparison(db: Session = Depends(get_db)):
    return build_provider_comparison_report(db)


@router.get("/providers/capabilities")
def get_adapter_capabilities():
    return {
        "total_adapters": len(get_all_licensed_adapters()),
        "adapters": [ad.get_capability_profile() for ad in get_all_licensed_adapters()],
    }


@router.get("/procurement")
def get_procurement_list(
    provider_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    data = list_procurement_records(db, provider_id=provider_id)
    if data["total_records"] == 0 and not provider_id:
        seed_default_procurement_records(db)
        data = list_procurement_records(db, provider_id=provider_id)
    recs = data["records"]
    data["records"] = recs[offset : offset + limit]
    data["limit"] = limit
    data["offset"] = offset
    return data


@router.post("/procurement")
def create_or_update_procurement(
    payload: ProcurementUpsertRequest,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    try:
        res = upsert_procurement_record(db, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"updated_by": user.email, "record": res}


@router.get("/coverage-benchmark")
def get_coverage_benchmarks(limit: int = Query(default=20, ge=1, le=100), db: Session = Depends(get_db)):
    return list_coverage_benchmarks(db, limit=limit)


@router.post("/coverage-benchmark/run")
def execute_coverage_benchmark(
    payload: CoverageBenchmarkRequest,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    res = run_provider_coverage_benchmark(db, provider_id=payload.provider_id, persist=True)
    return {"triggered_by": user.email, **res}


@router.get("/sample-validation")
def get_sample_validation_runs(limit: int = Query(default=30, ge=1, le=100), db: Session = Depends(get_db)):
    return list_sample_validations(db, limit=limit)


@router.post("/sample-validation")
def submit_sample_validation(
    payload: SampleValidationRequest,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    try:
        res = validate_sample_payload(
            db,
            provider_id=payload.provider_id,
            original_filename=payload.filename,
            raw_bytes=payload.content.encode("utf-8"),
            acquisition_date=payload.acquisition_date,
            license_or_sample_authorization=payload.license_or_sample_authorization,
            schema_name=payload.schema_name,
            expected_exchange=payload.expected_exchange,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"submitted_by": user.email, "sample": res}


@router.get("/v2-readiness")
def get_v2_readiness_alias(db: Session = Depends(get_db)):
    return evaluate_v2_snapshot_readiness(db)


# =====================================================================
# PHASE 16B: MULTI-PROVIDER ACQUISITION, CREDENTIAL VAULT & ORCHESTRATION
# =====================================================================

class ProviderConfigureRequest(BaseModel):
    credentials: Dict[str, str] = Field(..., min_length=1)
    token_expires_at: Optional[str] = None


class LicenseApproveRequest(BaseModel):
    license_evidence_ref: str = Field(..., min_length=5, max_length=256)


class ProviderTestSampleRequest(BaseModel):
    filename: str = Field(..., min_length=3, max_length=160)
    content: str = Field(..., min_length=5)
    schema_name: str = Field(..., min_length=3, max_length=64)
    license_or_sample_authorization: str = Field(..., min_length=3, max_length=200)
    acquisition_date: str = Field(default="2026-12-16", min_length=8, max_length=32)
    expected_exchange: str = Field(default="NSE", min_length=3, max_length=8)


class AcquisitionStartRequest(BaseModel):
    provider_id: str = Field(..., min_length=2, max_length=64)
    dataset_type: str = Field(default="HISTORICAL_OHLCV")
    symbols: List[str] = Field(default_factory=lambda: ["RELIANCE", "TCS"])
    exchanges: List[str] = Field(default_factory=lambda: ["NSE"])
    timeframe: str = Field(default="1d")
    date_start: str = Field(default="2024-01-01")
    date_end: str = Field(default="2026-12-11")
    job_mode: str = Field(default="BACKFILL")
    run_in_background: bool = Field(default=False)


def _unified_store_counts(db: Session) -> Dict[str, Any]:
    unified_bars = db.scalar(select(func.count()).select_from(UnifiedMarketBar)) or 0
    intraday_bars = db.scalar(
        select(func.count()).select_from(UnifiedMarketBar).where(UnifiedMarketBar.timeframe != "1d")
    ) or 0
    yahoo_candles = db.scalar(select(func.count()).select_from(HistoricalCandle)) or 0
    fundamentals = db.scalar(select(func.count()).select_from(UnifiedCorporateFundamental)) or 0
    return {
        "unified_licensed_bars": unified_bars,
        "unified_intraday_bars": intraday_bars,
        "yahoo_delayed_candles": yahoo_candles,
        "unified_fundamentals": fundamentals,
    }


def _get_or_seed_delisted_v2(db: Session) -> Dict[str, Any]:
    rows = db.execute(select(DelistedRecoveryRecord).order_by(asc(DelistedRecoveryRecord.symbol))).scalars().all()
    if not rows:
        return refresh_delisted_recovery_statuses(db)
    counts: Dict[str, int] = {}
    ents = []
    for r in rows:
        counts[r.recovery_status] = counts.get(r.recovery_status, 0) + 1
        ents.append({
            "symbol": r.symbol,
            "isin": r.isin,
            "exchange": r.exchange,
            "lifecycle_status": r.lifecycle_status,
            "recovery_status": r.recovery_status,
            "source_provider": r.source_provider,
            "recovered_bars_count": r.recovered_bars_count,
            "recovered_date_start": r.recovered_date_start,
            "recovered_date_end": r.recovered_date_end,
            "survivor_substitution_prohibited": r.survivor_substitution_prohibited,
            "notes": r.notes,
        })
    return {"total_priority_entities": len(ents), "status_counts": counts, "entities": ents}


@router.get("/providers")
def list_providers_v2(db: Session = Depends(get_db)):
    vaults = {v["provider_id"]: v for v in list_vault_summaries(db)}
    usage = {u["provider_id"]: u for u in list_usage_cost_ledgers(db)}
    adapters = get_all_v2_adapters(db=db)
    items = []
    for ad in adapters:
        v = vaults.get(ad.provider_id, {})
        u = usage.get(ad.provider_id, {})
        items.append({
            "provider_id": ad.provider_id,
            "provider_name": ad.provider_name,
            "is_official_exchange": ad.is_official_exchange,
            "supported_exchanges": list(ad.supported_exchanges),
            "coverage": ad.get_data_coverage(),
            "rate_limits": ad.get_request_limits(),
            "vault": v,
            "usage": u,
        })
    return {"total_providers": len(items), "providers": items}


@router.get("/providers/health")
def get_providers_health(db: Session = Depends(get_db)):
    vaults = {v["provider_id"]: v for v in list_vault_summaries(db)}
    out = []
    for ad in get_all_v2_adapters(db=db):
        cfg = ad.validate_configuration()
        v = vaults.get(ad.provider_id, {})
        out.append({
            "provider_id": ad.provider_id,
            "provider_name": ad.provider_name,
            "configured": cfg["valid"],
            "provider_state": v.get("provider_state", cfg["state"]),
            "license_approved": bool(v.get("license_approved", False)),
            "sample_validated": bool(v.get("sample_validated", False)),
            "rate_limit_rpm": ad.default_rpm,
            "last_verified_at": v.get("last_verified_at"),
            "last_sync_at": v.get("last_sync_at"),
            "last_error": v.get("last_error") or (None if cfg["valid"] else cfg["detail"]),
        })
    return {"total": len(out), "providers": out}


@router.post("/providers/{provider_id}/configure")
def configure_provider_vault_endpoint(
    provider_id: str,
    payload: ProviderConfigureRequest,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    from datetime import datetime
    exp = datetime.fromisoformat(payload.token_expires_at) if payload.token_expires_at else None
    try:
        res = configure_provider_credentials(db, provider_id, payload.credentials, token_expires_at=exp, actor_email=user.email)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"configured_by": user.email, "vault": res}


@router.post("/providers/{provider_id}/verify")
def verify_provider_endpoint(
    provider_id: str,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    try:
        res = verify_provider_connection_v2(db, provider_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"verified_by": user.email, **res}


@router.post("/providers/{provider_id}/license/approve")
def approve_license_endpoint(
    provider_id: str,
    payload: LicenseApproveRequest,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    try:
        res = approve_provider_license(db, provider_id, payload.license_evidence_ref, approved_by=user.email)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"approved_by": user.email, "vault": res}


@router.post("/providers/{provider_id}/test-sample")
def test_provider_sample_endpoint(
    provider_id: str,
    payload: ProviderTestSampleRequest,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    cid = canonical_provider_id(provider_id)
    try:
        sample = validate_sample_payload(
            db,
            provider_id=cid,
            original_filename=payload.filename,
            raw_bytes=payload.content.encode("utf-8"),
            acquisition_date=payload.acquisition_date,
            license_or_sample_authorization=payload.license_or_sample_authorization,
            schema_name=payload.schema_name,
            expected_exchange=payload.expected_exchange,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if sample["validation_status"] == "ACCEPTED_SAMPLE_ONLY":
        seed_provider_vaults(db)
        v = db.execute(select(ProviderCredentialVault).where(ProviderCredentialVault.provider_id == cid)).scalar_one_or_none()
        if v:
            v.sample_validated = True
            if v.license_approved:
                v.provider_state = "INGESTION_ENABLED"
            elif v.provider_state in ("AUTHENTICATED", "CONNECTION_VERIFIED", "LICENSE_PENDING", "SAMPLE_PENDING"):
                v.provider_state = "SAMPLE_VALIDATED"
            db.commit()
    return {"tested_by": user.email, "sample": sample}


@router.post("/providers/{provider_id}/sync")
def trigger_provider_sync_endpoint(
    provider_id: str,
    payload: Optional[AcquisitionStartRequest] = None,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    req = payload or AcquisitionStartRequest(provider_id=provider_id, job_mode="INCREMENTAL_DAILY")
    try:
        job = start_acquisition_job(
            db,
            provider_id=provider_id,
            dataset_type=req.dataset_type,
            symbols=req.symbols,
            exchanges=req.exchanges,
            timeframe=req.timeframe,
            date_start=req.date_start,
            date_end=req.date_end,
            job_mode=req.job_mode,
            triggered_by=user.email,
            execute_now=not req.run_in_background,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if req.run_in_background and job["status"] == "QUEUED":
        task_ref = dispatch_acquisition_background(job["job_id"])
        row = db.execute(select(DataAcquisitionJob).where(DataAcquisitionJob.job_id == job["job_id"])).scalar_one()
        row.celery_task_id = task_ref
        db.commit()
        job["celery_task_id"] = task_ref
    return {"triggered_by": user.email, "job": job}


@router.post("/acquisition/start")
def start_acquisition_endpoint(
    payload: AcquisitionStartRequest,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    try:
        job = start_acquisition_job(
            db,
            provider_id=payload.provider_id,
            dataset_type=payload.dataset_type,
            symbols=payload.symbols,
            exchanges=payload.exchanges,
            timeframe=payload.timeframe,
            date_start=payload.date_start,
            date_end=payload.date_end,
            job_mode=payload.job_mode,
            triggered_by=user.email,
            execute_now=not payload.run_in_background,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if payload.run_in_background and job["status"] == "QUEUED":
        task_ref = dispatch_acquisition_background(job["job_id"])
        row = db.execute(select(DataAcquisitionJob).where(DataAcquisitionJob.job_id == job["job_id"])).scalar_one()
        row.celery_task_id = task_ref
        db.commit()
        job["celery_task_id"] = task_ref
    return {"triggered_by": user.email, "job": job}


@router.get("/acquisition/jobs")
def get_acquisition_jobs_endpoint(limit: int = Query(default=40, ge=1, le=200), db: Session = Depends(get_db)):
    return list_acquisition_jobs(db, limit=limit)


@router.get("/acquisition/jobs/{job_id}")
def get_acquisition_job_detail(job_id: str, db: Session = Depends(get_db)):
    row = db.execute(select(DataAcquisitionJob).where(DataAcquisitionJob.job_id == job_id)).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    return serialize_job(row)


@router.post("/acquisition/jobs/{job_id}/cancel")
def cancel_acquisition_job_endpoint(
    job_id: str,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    try:
        res = cancel_acquisition_job(db, job_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"cancelled_by": user.email, "job": res}


@router.post("/acquisition/jobs/{job_id}/resume")
def resume_acquisition_job_endpoint(
    job_id: str,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    try:
        res = execute_acquisition_job(db, job_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"resumed_by": user.email, "job": res}


@router.get("/coverage")
def get_unified_coverage_endpoint(db: Session = Depends(get_db)):
    return {
        "benchmarks": list_coverage_benchmarks(db),
        "delisted_recovery_v2": _get_or_seed_delisted_v2(db),
        "unified_counts": _unified_store_counts(db),
    }


@router.get("/readiness")
def get_institutional_readiness(db: Session = Depends(get_db)):
    settings = get_settings()
    v2 = evaluate_v2_snapshot_readiness(db)
    vaults = list_vault_summaries(db)
    licensed_ok = any(v["license_approved"] for v in vaults)
    counts = _unified_store_counts(db)
    data_acquired = counts["unified_licensed_bars"] > 0
    return {
        "engineering_complete": True,
        "data_acquisition_complete": data_acquired,
        "license_verified": licensed_ok,
        "institutional_dataset_ready": bool(v2["status"] == "MINTED" and v2["gates_passed_count"] == 12),
        "allow_live_execution": settings.ALLOW_LIVE_EXECUTION,
        "v2_snapshot_status": v2,
        "unified_counts": counts,
    }


# =====================================================================
# PHASE 17A: PROVIDER ONBOARDING WIZARD, LICENCE EVIDENCE & DATASET APPROVAL
# =====================================================================

class OnboardingConfigureRequest(BaseModel):
    credentials: Dict[str, str] = Field(..., min_length=1)
    token_expires_at: Optional[str] = None
    rotate: bool = False


class LicenseEvidenceUploadRequest(BaseModel):
    product_name: str = Field(..., min_length=2, max_length=160)
    license_document_ref: str = Field(..., min_length=5, max_length=200)
    effective_date: str = Field(..., min_length=8, max_length=32)
    expiry_date: str = Field(..., min_length=8, max_length=32)
    permitted_exchanges: List[str] = Field(default_factory=lambda: ["NSE"])
    permitted_datasets: List[str] = Field(default_factory=lambda: ["HISTORICAL_OHLCV"])
    historical_data_rights: str = "REQUIRES_CONFIRMATION"
    internal_research_rights: str = "REQUIRES_CONFIRMATION"
    commercial_use_rights: str = "PROHIBITED"
    derived_data_rights: str = "REQUIRES_CONFIRMATION"
    storage_retention_terms: str = "REQUIRES_CONFIRMATION"
    redistribution_restrictions: str = "STRICTLY_PROHIBITED"
    seat_user_restrictions: str = "Single named private researcher"
    notes: Optional[str] = None


class ApproveLicenseStage5Request(BaseModel):
    evidence_id_or_ref: str = Field(..., min_length=4, max_length=200)
    decision: str = Field(default="APPROVED")
    notes: Optional[str] = None


class DatasetApproveRequest(BaseModel):
    decision: str = Field(default="APPROVED_FOR_RESEARCH")
    notes: Optional[str] = None


@router.get("/onboarding/providers")
def get_onboarding_providers_endpoint(db: Session = Depends(get_db)):
    return get_onboarding_providers_overview(db)


@router.get("/onboarding/audit")
def get_onboarding_audit_endpoint(limit: int = Query(default=80, ge=1, le=300), db: Session = Depends(get_db)):
    return get_onboarding_audit_logs(db, limit=limit)


@router.get("/onboarding/{provider_id}")
def get_onboarding_provider_endpoint(provider_id: str, db: Session = Depends(get_db)):
    try:
        return get_provider_onboarding_detail(db, provider_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/onboarding/{provider_id}/requirements")
def get_onboarding_requirements_endpoint(provider_id: str, db: Session = Depends(get_db)):
    try:
        return get_provider_requirements(db, provider_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/onboarding/{provider_id}/configure")
def onboarding_configure_endpoint(
    provider_id: str,
    payload: OnboardingConfigureRequest,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    from datetime import datetime
    exp = datetime.fromisoformat(payload.token_expires_at) if payload.token_expires_at else None
    try:
        vault = configure_provider_credentials(
            db,
            provider_id,
            payload.credentials,
            token_expires_at=exp,
            actor_email=user.email,
            rotate=payload.rotate,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    res: Dict[str, Any] = {"configured_by": user.email, "vault": vault}
    if canonical_provider_id(provider_id) == "zerodha_kite_connect" and payload.credentials.get("KITE_API_KEY"):
        res["kite_oauth_login_url"] = build_kite_oauth_login_url(payload.credentials["KITE_API_KEY"])
    return res


@router.delete("/onboarding/{provider_id}/credentials")
def onboarding_delete_credentials_endpoint(
    provider_id: str,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    try:
        res = delete_provider_credentials(db, provider_id, actor_email=user.email)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"deleted_by": user.email, "vault": res}


@router.post("/onboarding/{provider_id}/verify")
def onboarding_verify_endpoint(
    provider_id: str,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    try:
        res = verify_provider_connection_stage4(db, provider_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"verified_by": user.email, **res}


@router.post("/onboarding/{provider_id}/license-evidence")
def onboarding_license_evidence_endpoint(
    provider_id: str,
    payload: LicenseEvidenceUploadRequest,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    try:
        ev = submit_license_evidence(db, provider_id, payload.model_dump(), submitted_by=user.email)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"submitted_by": user.email, "evidence": ev}


@router.post("/onboarding/{provider_id}/approve-license")
def onboarding_approve_license_endpoint(
    provider_id: str,
    payload: ApproveLicenseStage5Request,
    user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    try:
        res = approve_provider_license_stage5(
            db,
            provider_id,
            payload.evidence_id_or_ref,
            approved_by=user.email,
            decision=payload.decision,
            notes=payload.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"approved_by": user.email, **res}


@router.post("/onboarding/{provider_id}/validate-sample")
def onboarding_validate_sample_endpoint(
    provider_id: str,
    payload: ProviderTestSampleRequest,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    return test_provider_sample_endpoint(provider_id=provider_id, payload=payload, user=user, db=db)


@router.post("/onboarding/{provider_id}/acquire")
def onboarding_acquire_endpoint(
    provider_id: str,
    payload: Optional[AcquisitionStartRequest] = None,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    req = payload or AcquisitionStartRequest(provider_id=provider_id)
    req.provider_id = provider_id
    return start_acquisition_endpoint(payload=req, user=user, db=db)


@router.get("/datasets")
def get_datasets_endpoint(db: Session = Depends(get_db)):
    return list_institutional_datasets(db)


@router.get("/datasets/{dataset_id}/readiness")
def get_dataset_readiness_endpoint(dataset_id: str, db: Session = Depends(get_db)):
    try:
        return get_dataset_readiness_detail(db, dataset_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/datasets/{dataset_id}/approve")
def approve_dataset_endpoint(
    dataset_id: str,
    payload: DatasetApproveRequest,
    user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    try:
        res = approve_or_reject_dataset(db, dataset_id, decision=payload.decision, actor_email=user.email, notes=payload.notes)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"reviewed_by": user.email, "dataset": res}
