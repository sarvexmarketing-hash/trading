"""Phase 17A Module 1: 8-Stage Provider Onboarding Wizard, License Evidence & 15-State Dataset Approval Governance."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import asc, desc, func, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.db.models import (
    AuditLog,
    CorporateActionLedger,
    DataAcquisitionJob,
    DataReconciliationIssue,
    DatasetSnapshot,
    DelistedRecoveryRecord,
    HistoricalCandle,
    HistoricalIndexMembership,
    InstitutionalDatasetApproval,
    MultiSourceReconciliationRecord,
    ProviderCredentialVault,
    ProviderEvaluationRecord,
    ProviderLicenseEvidence,
    ProviderOnboardingRecord,
    RawDataArchiveRecord,
    SampleDataValidationRun,
    SecurityMaster,
    UnifiedCorporateFundamental,
    UnifiedMarketBar,
)
from app.market_data.institutional.acquisition_engine import (
    list_usage_cost_ledgers,
    ProviderOrchestrator,
    verify_provider_connection_v2,
)
from app.market_data.institutional.credential_vault import (
    approve_provider_license,
    canonical_provider_id,
    list_vault_summaries,
    PROVIDER_ENV_KEYS,
    seed_provider_vaults,
)
from app.market_data.institutional.delisted_recovery import evaluate_v2_snapshot_readiness
from app.market_data.institutional.provider_adapters_v2 import BaseInstitutionalProvider, get_institutional_adapter
from app.market_data.institutional.provider_comparison import build_provider_comparison_report

DATASET_LIFECYCLE_STATES = (
    "NOT_CONFIGURED",
    "CONFIGURED",
    "AUTHENTICATION_PENDING",
    "AUTHENTICATED",
    "LICENSE_PENDING",
    "LICENSE_VERIFIED",
    "SAMPLE_PENDING",
    "SAMPLE_VALIDATED",
    "ACQUISITION_PENDING",
    "ACQUISITION_RUNNING",
    "ACQUISITION_COMPLETED",
    "QUALITY_REVIEW",
    "APPROVED_FOR_RESEARCH",
    "REJECTED",
    "SUSPENDED",
)

PROVIDER_ONBOARDING_SPECS: Dict[str, Dict[str, Any]] = {
    "nse_data_analytics": {
        "official_source_url": "https://www.nseindia.com/products-services/data-and-info-vending-nse-data-analytics",
        "category": "EXCHANGE_ARCHIVE",
        "available_products": [
            "NSE CM Historical UDiFF Bhavcopy",
            "NSE Historical Equity & Corporate Actions",
            "NSE Indices Historical Constituents (Separate NSE Indices Agreement)",
        ],
        "supported_datasets": ["NSE_EQUITIES", "HISTORICAL_OHLCV", "CORPORATE_ACTIONS", "DELISTED_SECURITIES", "INDEX_CONSTITUENTS"],
        "known_limitations": [
            "Requires separate NSE Indices Ltd contract for NIFTY 50/100/200/500 historical weights & membership intervals.",
            "EOD Bhavcopy CSV archive mechanism; no self-serve public REST API.",
        ],
        "requirements_checklist": [
            {"req_id": "NSE-1", "title": "Authorized NSE Data & Analytics subscription", "detail": "Executed product agreement with DotEx / NSE Data & Analytics Ltd."},
            {"req_id": "NSE-2", "title": "Authorized CM Bhavcopy / UDiFF archive drop", "detail": "Configure NSE_AUTHORIZED_DROP_DIR with valid official CSV archives."},
            {"req_id": "NSE-3", "title": "Applicable data-use & retention licence", "detail": "Upload signed license document reference & approve scope before ingestion."},
            {"req_id": "NSE-4", "title": "Separate NSE Indices Ltd agreement (if PIT constituents required)", "detail": "Standard NSE CM data licence does not automatically authorize index constituents."},
        ],
        "credential_fields": [
            {"key": "NSE_AUTHORIZED_DROP_DIR", "label": "Authorized NSE Bhavcopy Drop Directory (CSV/UDiFF)", "secret": False},
        ],
        "delivery_mechanisms": ["Authorized SFTP / Portal Archive CSV Drop (`NSE_AUTHORIZED_DROP_DIR`)", "UDiFF / CM Bhavcopy CSV"],
        "rate_limits_doc": "Archive drop batch ingestion (120 rpm local scanner)",
    },
    "bse_india": {
        "official_source_url": "https://www.bseindia.com",
        "category": "EXCHANGE_ARCHIVE",
        "available_products": [
            "BSE Equity Historical Bhavcopy",
            "BSE Security Master & Corporate Actions",
            "SENSEX / BSE 500 Constituents (Separate Asia Index License)",
        ],
        "supported_datasets": ["BSE_EQUITIES", "HISTORICAL_OHLCV", "CORPORATE_ACTIONS", "DELISTED_SECURITIES", "INDEX_CONSTITUENTS"],
        "known_limitations": [
            "NSE subscription does NOT cover BSE equities or BSE-only delisted scrips.",
            "Asia Index Pvt. Ltd. historical SENSEX/BSE constituent license required separately.",
        ],
        "requirements_checklist": [
            {"req_id": "BSE-1", "title": "BSE Domestic Datafeed / Historical entitlement", "detail": "Written approval from BSE Domestic Data Services (datafeed.sales@bseindia.com)."},
            {"req_id": "BSE-2", "title": "Authorized BSE Bhavcopy archive delivery", "detail": "Configure BSE_AUTHORIZED_DROP_DIR containing licensed BSE equity CSVs."},
            {"req_id": "BSE-3", "title": "Applicable BSE licence evidence", "detail": "Record effective/expiry dates, permitted BSE datasets & retention terms."},
        ],
        "credential_fields": [
            {"key": "BSE_AUTHORIZED_DROP_DIR", "label": "Authorized BSE Bhavcopy Drop Directory (CSV)", "secret": False},
        ],
        "delivery_mechanisms": ["Authorized BSE Datafeed SFTP / CSV Archive Drop (`BSE_AUTHORIZED_DROP_DIR`)"],
        "rate_limits_doc": "Archive drop batch ingestion (120 rpm local scanner)",
    },
    "zerodha_kite_connect": {
        "official_source_url": "https://kite.trade/docs/connect/v3/",
        "category": "BROKER_API",
        "available_products": [
            "Kite Connect Plan (INR 500/month): REST Historical Candles, Instruments Master, WebSocket Streaming",
        ],
        "supported_datasets": ["NSE_EQUITIES", "BSE_EQUITIES", "HISTORICAL_OHLCV", "INTRADAY_CANDLES"],
        "known_limitations": [
            "ACTIVE instruments only — NOT_SUPPORTED for delisted/merged equities or historical NIFTY/SENSEX constituents.",
            "OAuth access_token expires daily and must be rotated/re-authenticated cleanly.",
        ],
        "requirements_checklist": [
            {"req_id": "KITE-1", "title": "Kite Connect paid app API key (Connect INR 500/mo tier)", "detail": "Personal Free tier lacks historical candles and real-time market data."},
            {"req_id": "KITE-2", "title": "API secret & authorized daily OAuth session", "detail": "Authenticate via Kite OAuth login flow and vault daily access_token."},
            {"req_id": "KITE-3", "title": "Usage & non-redistribution compliance", "detail": "Verify personal/internal backtesting scope; never assume institutional redistribution rights."},
        ],
        "credential_fields": [
            {"key": "KITE_API_KEY", "label": "Kite Connect API Key", "secret": True},
            {"key": "KITE_ACCESS_TOKEN", "label": "Kite OAuth Access Token", "secret": True},
            {"key": "KITE_API_SECRET", "label": "Kite API Secret (Optional for OAuth exchange)", "secret": True},
        ],
        "delivery_mechanisms": ["Kite Connect v3 OAuth2 HTTPS REST (`/instruments`, `/instruments/historical`)", "WebSocket streaming"],
        "rate_limits_doc": "3 requests / second on historical candles (`180 rpm`)",
    },
    "truedata": {
        "official_source_url": "https://www.truedata.in/",
        "category": "INSTITUTIONAL_VENDOR",
        "available_products": [
            "TrueData Commercial Market Data REST + WebSocket API (NSE/BSE Equities, Intraday, Option Greeks)",
        ],
        "supported_datasets": ["NSE_EQUITIES", "BSE_EQUITIES", "HISTORICAL_OHLCV", "INTRADAY_CANDLES"],
        "known_limitations": [
            "Desktop Velocity subscriptions (INR 1,699–3,299/mo) are STRICTLY separate from commercial API credentials.",
            "Exchange compliance fees & extended intraday lookback beyond 6m/5d require commercial vendor confirmation.",
        ],
        "requirements_checklist": [
            {"req_id": "TD-1", "title": "Commercial Market Data API account", "detail": "Programmatic REST/WebSocket subscription (do not supply Velocity desktop credentials as proof of API rights)."},
            {"req_id": "TD-2", "title": "Authorized TrueData API credentials", "detail": "Configure TRUEDATA_API_USER & TRUEDATA_API_PASSWORD securely in vault."},
            {"req_id": "TD-3", "title": "Exchange permission & use-case declaration", "detail": "Attach TrueData written API license & statutory exchange entitlement."},
        ],
        "credential_fields": [
            {"key": "TRUEDATA_API_USER", "label": "TrueData API Username", "secret": False},
            {"key": "TRUEDATA_API_PASSWORD", "label": "TrueData API Password", "secret": True},
        ],
        "delivery_mechanisms": ["TrueData OAuth Bearer (`auth.truedata.in/token`) + History REST (`history.truedata.in/getbars`)"],
        "rate_limits_doc": "Tick history: 300 rpm (5/s) · Minute bars: 600 rpm (10/s)",
    },
    "eodhd": {
        "official_source_url": "https://eodhd.com/",
        "category": "GLOBAL_VENDOR",
        "available_products": [
            "EOD All-World (USD 19.99/mo, includes delisted=1)",
            "All-In-One (USD 99.99/mo: EOD + Intraday + Fundamentals + Corporate Actions)",
        ],
        "supported_datasets": ["NSE_EQUITIES", "BSE_EQUITIES", "HISTORICAL_OHLCV", "INTRADAY_CANDLES", "DELISTED_SECURITIES", "CORPORATE_ACTIONS", "FUNDAMENTALS"],
        "known_limitations": [
            "Third-party aggregator — NOT an official NSE or BSE exchange feed.",
            "Non-US exchange & delisted history typically bounded to ~6-7 years; requires real sample audit for Indian splits/demergers.",
        ],
        "requirements_checklist": [
            {"req_id": "EOD-1", "title": "Paid EODHD subscription & API token", "detail": "Free tier (20 calls/day, 1y) is insufficient for research acquisition."},
            {"req_id": "EOD-2", "title": "Verify Indian exchange (.NSE/.BSE) & delisted=1 depth via sample", "detail": "Sample-validate splits/dividends and post-cancellation retention permissions."},
            {"req_id": "EOD-3", "title": "Confirm storage & research rights", "detail": "Document exact plan tier & permissible local database caching."},
        ],
        "credential_fields": [
            {"key": "EODHD_API_TOKEN", "label": "EODHD API Token", "secret": True},
        ],
        "delivery_mechanisms": ["EODHD HTTPS REST (`/api/user`, `/api/exchange-symbol-list?delisted=1`, `/api/eod`, `/api/fundamentals`)"],
        "rate_limits_doc": "100,000 API calls/day · 1,000 HTTP requests/min on paid plans (EOD=1, Intraday=5, Fundamentals=10 calls)",
    },
    "cmie_prowessdx": {
        "official_source_url": "https://prowessdx.cmie.com/",
        "category": "INSTITUTIONAL_VENDOR",
        "available_products": [
            "CMIE Prowessdx Survivorship-Free Corporate Financials, Ownership, Dead Entities & Daily Returns (1989/1990+)",
        ],
        "supported_datasets": ["NSE_EQUITIES", "BSE_EQUITIES", "FUNDAMENTALS", "DELISTED_SECURITIES", "CORPORATE_ACTIONS", "HISTORICAL_OHLCV"],
        "known_limitations": [
            "No public REST API — uses institutional IP/SSO 5-step Web Extraction Wizard producing delimited `.txt`/`.csv` files.",
            "Evaluated as supplementary corporate-history & survivorship-free fundamental source; does not provide intraday candles.",
        ],
        "requirements_checklist": [
            {"req_id": "CMIE-1", "title": "CMIE Prowessdx institutional license agreement", "detail": "Confirm private research seat eligibility & non-redistribution compliance."},
            {"req_id": "CMIE-2", "title": "Permitted delimited `.txt`/`.csv` export drop", "detail": "Configure CMIE_ARCHIVE_DIR with licensed Prowessdx vintage exports."},
            {"req_id": "CMIE-3", "title": "Attach vintage & usage license evidence", "detail": "Record licensed vintage cutoff & storage retention terms before ingest."},
        ],
        "credential_fields": [
            {"key": "CMIE_ARCHIVE_DIR", "label": "CMIE Prowessdx Delimited Export Directory (.txt/.csv)", "secret": False},
        ],
        "delivery_mechanisms": ["Prowessdx 5-Step Web Extraction Wizard -> Delimited `.txt` / `.csv` (`CMIE_ARCHIVE_DIR`)"],
        "rate_limits_doc": "Local archive export parsing (60 rpm scanner)",
    },
}


def build_kite_oauth_login_url(api_key: str) -> str:
    """Official Zerodha Kite v3 OAuth login URL for interactive operator token generation."""
    return f"https://kite.trade/connect/login?v=3&api_key={api_key.strip()}"


def _provider_eight_stages(
    db: Session,
    pid: str,
    vault: Dict[str, Any],
    evidences: List[Dict[str, Any]],
    samples: List[Dict[str, Any]],
    jobs: List[Dict[str, Any]],
    dataset_rows: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    has_creds = len(vault.get("configured_keys") or []) > 0 and vault.get("provider_state") != "MISSING_CREDENTIALS"
    state = vault.get("provider_state", "NOT_CONFIGURED")
    conn_ok = state in ("AUTHENTICATED", "CONNECTION_VERIFIED", "SAMPLE_VALIDATED", "INGESTION_ENABLED", "LICENSE_VERIFIED") and bool(vault.get("last_verified_at"))
    lic_ok = bool(vault.get("license_approved"))
    samp_ok = any(s["validation_status"] == "ACCEPTED_SAMPLE_ONLY" for s in samples)
    acq_ok = any(j["status"] == "COMPLETED" and j["records_acquired"] > 0 for j in jobs)
    ds_ok = any(d["lifecycle_state"] == "APPROVED_FOR_RESEARCH" for d in dataset_rows)

    return [
        {"stage": 1, "name": "PROVIDER_SELECTION", "status": "DONE", "detail": PROVIDER_ONBOARDING_SPECS[pid]["category"]},
        {"stage": 2, "name": "REQUIREMENTS", "status": "DONE", "detail": f"{len(PROVIDER_ONBOARDING_SPECS[pid]['requirements_checklist'])} requirements mapped"},
        {"stage": 3, "name": "SECURE_CONFIGURATION", "status": "DONE" if has_creds else "PENDING", "detail": "Encrypted in vault" if has_creds else "Missing credentials"},
        {"stage": 4, "name": "CONNECTION_VERIFICATION", "status": "DONE" if conn_ok else ("FAILED" if state == "AUTHENTICATION_FAILED" else "PENDING"), "detail": vault.get("last_verified_at") or "Unverified externally"},
        {"stage": 5, "name": "LICENCE_VERIFICATION", "status": "DONE" if lic_ok else ("REVIEW" if evidences else "PENDING"), "detail": vault.get("license_evidence_ref") or f"{len(evidences)} uploaded / awaiting approval"},
        {"stage": 6, "name": "SAMPLE_VALIDATION", "status": "DONE" if samp_ok else "PENDING", "detail": f"{len(samples)} sample run(s)"},
        {"stage": 7, "name": "HISTORICAL_ACQUISITION", "status": "DONE" if acq_ok else ("BLOCKED" if not lic_ok else "READY"), "detail": f"{len(jobs)} acquisition job(s)"},
        {"stage": 8, "name": "FINAL_APPROVAL", "status": "DONE" if ds_ok else "PENDING", "detail": "Approved for research" if ds_ok else "Blocked on prerequisites"},
    ]


def get_onboarding_providers_overview(db: Session) -> Dict[str, Any]:
    seed_provider_vaults(db)
    comp = build_provider_comparison_report(db)
    comp_map = {p["provider_id"]: p for p in comp["providers"]}
    vaults = {v["provider_id"]: v for v in list_vault_summaries(db)}
    usage = {u["provider_id"]: u for u in list_usage_cost_ledgers(db)}
    evidences = list_license_evidences(db)
    samples = db.execute(select(SampleDataValidationRun).order_by(desc(SampleDataValidationRun.created_at))).scalars().all()
    jobs = db.execute(select(DataAcquisitionJob).order_by(desc(DataAcquisitionJob.created_at))).scalars().all()
    datasets = list_institutional_datasets(db)["datasets"]

    out = []
    for pid, spec in PROVIDER_ONBOARDING_SPECS.items():
        v = vaults.get(pid, {})
        c = comp_map.get(pid, {})
        u = usage.get(pid, {})
        p_ev = [e for e in evidences if e["provider_id"] == pid]
        p_samp = [{"sample_id": s.sample_id, "validation_status": s.validation_status} for s in samples if canonical_provider_id(s.provider_id) == pid]
        p_jobs = [{"job_id": j.job_id, "status": j.status, "records_acquired": j.records_acquired} for j in jobs if j.provider_id == pid]
        p_ds = [d for d in datasets if d["provider_id"] == pid]
        stages = _provider_eight_stages(db, pid, v, p_ev, p_samp, p_jobs, p_ds)
        out.append({
            "provider_id": pid,
            "provider_name": c.get("provider_name", pid),
            "category": spec["category"],
            "official_source_url": spec["official_source_url"],
            "available_products": spec["available_products"],
            "supported_exchanges": c.get("exchange_coverage", []),
            "supported_datasets": spec["supported_datasets"],
            "known_limitations": spec["known_limitations"],
            "pricing_status": (c.get("published_pricing") or {}).get("published_summary", "UNKNOWN"),
            "licensing_status": c.get("license_status", "UNLICENSED_REQUIRES_SUBSCRIPTION"),
            "vault": v,
            "usage": u,
            "stages": stages,
            "credential_fields": spec["credential_fields"],
            "delivery_mechanisms": spec["delivery_mechanisms"],
            "rate_limits_doc": spec["rate_limits_doc"],
            "license_evidences": p_ev,
        })
    return {"total_providers": len(out), "providers": out}


def get_provider_onboarding_detail(db: Session, provider_id: str) -> Dict[str, Any]:
    cid = canonical_provider_id(provider_id)
    if cid not in PROVIDER_ONBOARDING_SPECS:
        raise ValueError(f"Unknown provider '{provider_id}'.")
    ov = get_onboarding_providers_overview(db)
    item = next(p for p in ov["providers"] if p["provider_id"] == cid)
    item["requirements_checklist"] = PROVIDER_ONBOARDING_SPECS[cid]["requirements_checklist"]
    if cid == "zerodha_kite_connect":
        keys = item["vault"].get("configured_keys") or []
        item["oauth_note"] = "After configuring KITE_API_KEY, launch https://kite.trade/connect/login?v=3&api_key=<KEY> to obtain a daily request_token / access_token."
    return item


def get_provider_requirements(db: Session, provider_id: str) -> Dict[str, Any]:
    cid = canonical_provider_id(provider_id)
    if cid not in PROVIDER_ONBOARDING_SPECS:
        raise ValueError(f"Unknown provider '{provider_id}'.")
    spec = PROVIDER_ONBOARDING_SPECS[cid]
    return {
        "provider_id": cid,
        "official_source_url": spec["official_source_url"],
        "requirements_checklist": spec["requirements_checklist"],
        "credential_fields": spec["credential_fields"],
        "delivery_mechanisms": spec["delivery_mechanisms"],
        "rate_limits_doc": spec["rate_limits_doc"],
        "known_limitations": spec["known_limitations"],
    }


def verify_provider_connection_stage4(
    db: Session,
    provider_id: str,
    adapter_override: Optional[BaseInstitutionalProvider] = None,
) -> Dict[str, Any]:
    """Enhanced Stage 4 check enforcing real external diagnostics, rate-limit metadata, and expiry detection."""
    cid = canonical_provider_id(provider_id)
    seed_provider_vaults(db)
    vault = db.execute(select(ProviderCredentialVault).where(ProviderCredentialVault.provider_id == cid)).scalar_one()

    # Check token expiry explicitly (e.g., Zerodha daily OAuth access token expiry)
    if vault.token_expires_at is not None:
        exp_dt = vault.token_expires_at if vault.token_expires_at.tzinfo else vault.token_expires_at.replace(tzinfo=timezone.utc)
        if exp_dt <= datetime.now(timezone.utc):
            vault.provider_state = "AUTHENTICATION_FAILED"
            vault.last_error = f"Access token expired at {exp_dt.isoformat()}. Rotate credentials required."
            record_audit_event(
                db,
                action="PROVIDER_TOKEN_EXPIRED",
                entity_type="provider_credential_vault",
                entity_id=cid,
                details={"expired_at": exp_dt.isoformat()},
            )
            db.commit()
            spec = PROVIDER_ONBOARDING_SPECS[cid]
            return {
                "provider_id": cid,
                "connected": False,
                "authenticated": False,
                "state": "AUTHENTICATION_FAILED",
                "license_verified": vault.license_approved,
                "available_delivery_mechanisms": spec["delivery_mechanisms"],
                "rate_limits": spec["rate_limits_doc"],
                "last_verified_at": vault.last_verified_at.isoformat() if vault.last_verified_at else None,
                "detail": vault.last_error,
            }

    res = verify_provider_connection_v2(db, cid, adapter_override=adapter_override)
    db.refresh(vault)
    spec = PROVIDER_ONBOARDING_SPECS[cid]
    adapter = adapter_override or get_institutional_adapter(cid, db=db)
    record_audit_event(
        db,
        action="PROVIDER_CONNECTION_VERIFIED" if res["connected"] else "PROVIDER_CONNECTION_FAILED",
        entity_type="provider_credential_vault",
        entity_id=cid,
        details={"connected": res["connected"], "state": res["state"]},
    )
    db.commit()
    return {
        **res,
        "authenticated": bool(res["connected"]),
        "account_subscription_status": "LICENSE_VERIFIED" if vault.license_approved else ("AUTH_ONLY_LICENSE_PENDING" if res["connected"] else "UNAVAILABLE"),
        "available_delivery_mechanisms": spec["delivery_mechanisms"],
        "rate_limits": adapter.get_request_limits(),
        "last_verified_at": vault.last_verified_at.isoformat() if vault.last_verified_at else None,
        "data_coverage": adapter.get_data_coverage(),
    }


def submit_license_evidence(
    db: Session,
    provider_id: str,
    payload: Dict[str, Any],
    submitted_by: str,
) -> Dict[str, Any]:
    """Attach formal licence metadata (NEVER auto-approves; status = PENDING_OWNER_APPROVAL)."""
    cid = canonical_provider_id(provider_id)
    if cid not in PROVIDER_ONBOARDING_SPECS:
        raise ValueError(f"Unknown provider '{provider_id}'.")

    doc_ref = str(payload.get("license_document_ref") or "").strip()
    if len(doc_ref) < 5:
        raise ValueError("license_document_ref must contain at least 5 characters.")

    ev_id = f"LIC-{uuid.uuid4().hex[:10].upper()}"
    rec = ProviderLicenseEvidence(
        evidence_id=ev_id,
        provider_id=cid,
        product_name=str(payload["product_name"]).strip(),
        license_document_ref=doc_ref,
        effective_date=str(payload["effective_date"]).strip(),
        expiry_date=str(payload["expiry_date"]).strip(),
        permitted_exchanges=list(payload.get("permitted_exchanges") or ["NSE"]),
        permitted_datasets=list(payload.get("permitted_datasets") or ["HISTORICAL_OHLCV"]),
        historical_data_rights=str(payload.get("historical_data_rights") or "REQUIRES_CONFIRMATION"),
        internal_research_rights=str(payload.get("internal_research_rights") or "REQUIRES_CONFIRMATION"),
        commercial_use_rights=str(payload.get("commercial_use_rights") or "PROHIBITED"),
        derived_data_rights=str(payload.get("derived_data_rights") or "REQUIRES_CONFIRMATION"),
        storage_retention_terms=str(payload.get("storage_retention_terms") or "REQUIRES_CONFIRMATION"),
        redistribution_restrictions=str(payload.get("redistribution_restrictions") or "STRICTLY_PROHIBITED"),
        seat_user_restrictions=str(payload.get("seat_user_restrictions") or "Single named private researcher"),
        review_status="PENDING_OWNER_APPROVAL",
        submitted_by=submitted_by,
        notes=payload.get("notes"),
    )
    db.add(rec)
    record_audit_event(
        db,
        action="PROVIDER_LICENSE_EVIDENCE_UPLOADED",
        entity_type="provider_license_evidence",
        entity_id=ev_id,
        details={"provider_id": cid, "doc_ref": doc_ref, "review_status": "PENDING_OWNER_APPROVAL", "submitted_by": submitted_by},
    )
    db.commit()
    db.refresh(rec)
    return serialize_license_evidence(rec)


def serialize_license_evidence(r: ProviderLicenseEvidence) -> Dict[str, Any]:
    return {
        "evidence_id": r.evidence_id,
        "provider_id": r.provider_id,
        "product_name": r.product_name,
        "license_document_ref": r.license_document_ref,
        "effective_date": r.effective_date,
        "expiry_date": r.expiry_date,
        "permitted_exchanges": r.permitted_exchanges,
        "permitted_datasets": r.permitted_datasets,
        "historical_data_rights": r.historical_data_rights,
        "internal_research_rights": r.internal_research_rights,
        "commercial_use_rights": r.commercial_use_rights,
        "derived_data_rights": r.derived_data_rights,
        "storage_retention_terms": r.storage_retention_terms,
        "redistribution_restrictions": r.redistribution_restrictions,
        "seat_user_restrictions": r.seat_user_restrictions,
        "review_status": r.review_status,
        "submitted_by": r.submitted_by,
        "approved_by": r.approved_by,
        "approved_at": r.approved_at.isoformat() if r.approved_at else None,
        "notes": r.notes,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


def list_license_evidences(db: Session, provider_id: Optional[str] = None) -> List[Dict[str, Any]]:
    stmt = select(ProviderLicenseEvidence).order_by(desc(ProviderLicenseEvidence.created_at))
    if provider_id:
        stmt = stmt.where(ProviderLicenseEvidence.provider_id == canonical_provider_id(provider_id))
    return [serialize_license_evidence(r) for r in db.execute(stmt).scalars().all()]


def approve_provider_license_stage5(
    db: Session,
    provider_id: str,
    evidence_id_or_ref: str,
    approved_by: str,
    decision: str = "APPROVED",
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    """Explicit owner/admin approval linking uploaded ProviderLicenseEvidence with ProviderCredentialVault."""
    cid = canonical_provider_id(provider_id)
    dec = decision.upper()
    if dec not in ("APPROVED", "REJECTED"):
        raise ValueError("Decision must be APPROVED or REJECTED.")

    ev_row = db.execute(
        select(ProviderLicenseEvidence).where(
            ProviderLicenseEvidence.provider_id == cid,
            (ProviderLicenseEvidence.evidence_id == evidence_id_or_ref) | (ProviderLicenseEvidence.license_document_ref == evidence_id_or_ref),
        )
    ).scalar_one_or_none()

    if dec == "REJECTED":
        if ev_row:
            ev_row.review_status = "REJECTED"
            ev_row.approved_by = approved_by
            ev_row.approved_at = datetime.now(timezone.utc)
            ev_row.notes = notes or ev_row.notes
        vault = db.execute(select(ProviderCredentialVault).where(ProviderCredentialVault.provider_id == cid)).scalar_one_or_none()
        if vault:
            vault.license_approved = False
            vault.provider_state = "LICENSE_PENDING"
        record_audit_event(db, action="PROVIDER_LICENSE_REJECTED", entity_type="provider_credential_vault", entity_id=cid, details={"approved_by": approved_by, "ref": evidence_id_or_ref})
        db.commit()
        return {"provider_id": cid, "review_status": "REJECTED", "license_approved": False}

    # Check expiry date if formal evidence attached
    if ev_row:
        today_s = datetime.now(timezone.utc).date().isoformat()
        if ev_row.expiry_date and ev_row.expiry_date < today_s:
            ev_row.review_status = "EXPIRED"
            db.commit()
            raise ValueError(f"Cannot approve expired licence evidence ({ev_row.expiry_date} < {today_s}).")
        ref_to_store = f"{ev_row.evidence_id}:{ev_row.license_document_ref}"
    else:
        ref_to_store = evidence_id_or_ref

    vault_res = approve_provider_license(db, cid, ref_to_store, approved_by=approved_by)
    if ev_row:
        ev_row.review_status = "APPROVED"
        ev_row.approved_by = approved_by
        ev_row.approved_at = datetime.now(timezone.utc)
        if notes:
            ev_row.notes = notes
        db.commit()
    return {"provider_id": cid, "review_status": "APPROVED", "vault": vault_res, "evidence": serialize_license_evidence(ev_row) if ev_row else None}


def _compute_dataset_state_and_gates(
    db: Session,
    ds: InstitutionalDatasetApproval,
) -> Dict[str, Any]:
    if ds.provider_id == "yahoo_finance_delayed":
        # Public research baseline preserved cleanly with explicit non-institutional warnings
        y_cnt = db.scalar(select(func.count()).select_from(HistoricalCandle)) or 0
        gates = {
            "provider_configured": True,
            "authenticated": True,
            "license_verified": False,
            "sample_validated": True,
            "acquisition_completed": y_cnt > 0,
            "pit_completeness_ok": False,
            "delisted_covered": False,
            "reconciliation_clean": False,
        }
        blockers = [
            "PUBLIC_NON_COMMERCIAL: Not a licensed NSE/BSE official exchange feed.",
            "SURVIVORSHIP_BIASED: Zero historical bars for 12 delisted/merged entities; 0 POINT_IN_TIME_VERIFIED index intervals.",
        ]
        if ds.lifecycle_state not in ("APPROVED_FOR_RESEARCH", "REJECTED", "SUSPENDED"):
            ds.lifecycle_state = "QUALITY_REVIEW"
        ds.pit_completeness_score = 0.7803
        ds.quality_gate_report = gates
        ds.blockers = blockers
        return {"gates": gates, "blockers": blockers, "eligible_for_promotion": False}

    # Institutional provider dataset evaluation
    seed_provider_vaults(db)
    v = db.execute(select(ProviderCredentialVault).where(ProviderCredentialVault.provider_id == ds.provider_id)).scalar_one_or_none()
    has_creds = bool(v and v.configured_keys and v.provider_state != "MISSING_CREDENTIALS")
    is_auth = bool(v and v.last_verified_at and v.provider_state not in ("MISSING_CREDENTIALS", "NOT_CONFIGURED", "AUTHENTICATION_FAILED"))
    lic_ok = bool(v and v.license_approved)
    samp_ok = bool(v and v.sample_validated)
    bars_cnt = db.scalar(
        select(func.count()).select_from(UnifiedMarketBar).where(
            UnifiedMarketBar.provider_id == ds.provider_id,
            UnifiedMarketBar.verification_status == "LICENSED_INGESTED",
        )
    ) or 0
    funds_cnt = db.scalar(
        select(func.count()).select_from(UnifiedCorporateFundamental).where(
            UnifiedCorporateFundamental.provider_id == ds.provider_id,
        )
    ) or 0
    running_jobs = db.scalar(
        select(func.count()).select_from(DataAcquisitionJob).where(
            DataAcquisitionJob.provider_id == ds.provider_id,
            DataAcquisitionJob.status.in_(("QUEUED", "RUNNING")),
        )
    ) or 0
    pit_cnt = db.scalar(
        select(func.count()).select_from(HistoricalIndexMembership).where(HistoricalIndexMembership.verification_status == "POINT_IN_TIME_VERIFIED")
    ) or 0
    delisted_verified = db.scalar(
        select(func.count()).select_from(DelistedRecoveryRecord).where(DelistedRecoveryRecord.recovery_status.in_(("VERIFIED_COMPLETE", "VERIFIED_PARTIAL")))
    ) or 0

    acq_done = (bars_cnt + funds_cnt) > 0
    pit_score = round(min(1.0, (0.5 if acq_done else 0.0) + (0.25 if delisted_verified > 0 else 0.0) + (0.25 if pit_cnt > 0 else 0.0)), 4)

    # Preserve manual REJECTED / SUSPENDED / APPROVED_FOR_RESEARCH if valid, else compute exact lifecycle stage
    if ds.lifecycle_state not in ("APPROVED_FOR_RESEARCH", "REJECTED", "SUSPENDED"):
        if not has_creds:
            ds.lifecycle_state = "NOT_CONFIGURED"
        elif running_jobs > 0:
            ds.lifecycle_state = "ACQUISITION_RUNNING"
        elif acq_done and lic_ok and samp_ok:
            ds.lifecycle_state = "QUALITY_REVIEW"
        elif acq_done:
            ds.lifecycle_state = "ACQUISITION_COMPLETED"
        elif samp_ok and lic_ok:
            ds.lifecycle_state = "ACQUISITION_PENDING"
        elif lic_ok:
            ds.lifecycle_state = "SAMPLE_PENDING"
        elif is_auth:
            ds.lifecycle_state = "LICENSE_PENDING"
        else:
            ds.lifecycle_state = "AUTHENTICATION_PENDING" if v and v.configured_keys else "CONFIGURED"

    gates = {
        "provider_configured": has_creds,
        "authenticated": is_auth,
        "license_verified": lic_ok,
        "sample_validated": samp_ok,
        "acquisition_completed": acq_done,
        "records_ingested": int(bars_cnt + funds_cnt),
        "delisted_entities_recovered": int(delisted_verified),
        "pit_constituents_verified": int(pit_cnt),
        "pit_completeness_ok": pit_score >= 0.75,
    }
    blockers: List[str] = []
    if not has_creds:
        blockers.append("NOT_CONFIGURED: Credentials or archive drop missing.")
    if not is_auth:
        blockers.append("AUTHENTICATION_PENDING: Provider handshake not verified.")
    if not lic_ok:
        blockers.append("LICENSE_PENDING: Written licence approval missing.")
    if not samp_ok:
        blockers.append("SAMPLE_PENDING: Authorized sample file validation incomplete.")
    if not acq_done:
        blockers.append("ACQUISITION_PENDING: Zero licensed bars/fundamentals acquired.")
    if ds.provider_id in ("nse_data_analytics", "bse_india", "eodhd", "cmie_prowessdx") and pit_score < 0.75:
        blockers.append(
            f"INCOMPLETE_PIT_COVERAGE: PIT completeness score {pit_score:.2f} < 0.75 (missing verified delisted recovery and/or PIT index constituents)."
        )

    ds.pit_completeness_score = pit_score
    ds.quality_gate_report = gates
    ds.blockers = blockers
    eligible = bool(has_creds and is_auth and lic_ok and samp_ok and acq_done and len(blockers) == 0)
    return {"gates": gates, "blockers": blockers, "eligible_for_promotion": eligible}


def seed_default_institutional_datasets(db: Session) -> List[InstitutionalDatasetApproval]:
    defaults = [
        {
            "dataset_id": "DS-YAHOO-NSE-10Y-V1",
            "dataset_name": "NSE 10Y Yahoo Finance Public Delayed Baseline",
            "dataset_version": "v1.0",
            "provider_id": "yahoo_finance_delayed",
            "snapshot_id": "SNAP-NSE-10Y-YAHOO-V1",
            "universe_definition": "44 NSE Equities + 10 Indices (survivorship-biased current cohort)",
            "ca_methodology": "Yahoo adjusted close (unverified splits/demergers)",
            "lifecycle_state": "QUALITY_REVIEW",
        },
        {
            "dataset_id": "DS-NSE-CM-BHAVCOPY-V2",
            "dataset_name": "NSE Cash Market UDiFF Official EOD Archive",
            "dataset_version": "v2.0",
            "provider_id": "nse_data_analytics",
            "snapshot_id": "SNAP-NSE-BSE-LICENSED-V2",
            "universe_definition": "NSE CM Equities + Dead ISINs (2016-2026)",
            "ca_methodology": "Raw exchange Bhavcopy + CA ledger adjustment",
            "lifecycle_state": "NOT_CONFIGURED",
        },
        {
            "dataset_id": "DS-BSE-EQ-BHAVCOPY-V2",
            "dataset_name": "BSE Equity Historical Bhavcopy Archive",
            "dataset_version": "v2.0",
            "provider_id": "bse_india",
            "snapshot_id": "SNAP-NSE-BSE-LICENSED-V2",
            "universe_definition": "BSE Equities (.BO) + Delisted Scrips",
            "ca_methodology": "Raw BSE Bhavcopy + CA ledger",
            "lifecycle_state": "NOT_CONFIGURED",
        },
        {
            "dataset_id": "DS-CMIE-PROWESSDX-V2",
            "dataset_name": "CMIE Prowessdx Survivorship-Free Corporate & Fundamental Dataset",
            "dataset_version": "v2.0",
            "provider_id": "cmie_prowessdx",
            "snapshot_id": "SNAP-NSE-BSE-LICENSED-V2",
            "universe_definition": "NSE/BSE Listed + Delisted + Merged Entities (1990+)",
            "ca_methodology": "CMIE unadjusted/total return & standardized statements",
            "lifecycle_state": "NOT_CONFIGURED",
        },
        {
            "dataset_id": "DS-EODHD-DELISTED-V2",
            "dataset_name": "EODHD NSE/BSE Active & Delisted Supplementary Dataset",
            "dataset_version": "v2.0",
            "provider_id": "eodhd",
            "snapshot_id": None,
            "universe_definition": "NSE/BSE 6-7Y Active + delisted=1 probe",
            "ca_methodology": "EODHD raw close + splits/dividend reconciliation required",
            "lifecycle_state": "NOT_CONFIGURED",
        },
        {
            "dataset_id": "DS-KITE-INTRADAY-V2",
            "dataset_name": "Zerodha Kite Connect Intraday Execution Dataset (Active Only)",
            "dataset_version": "v2.0",
            "provider_id": "zerodha_kite_connect",
            "snapshot_id": None,
            "universe_definition": "Active NSE/BSE equities (1m-1h, excludes dead ISINs)",
            "ca_methodology": "Kite chart-adjusted candles",
            "lifecycle_state": "NOT_CONFIGURED",
        },
        {
            "dataset_id": "DS-TRUEDATA-INTRADAY-V2",
            "dataset_name": "TrueData Commercial Intraday & Tick Dataset",
            "dataset_version": "v2.0",
            "provider_id": "truedata",
            "snapshot_id": None,
            "universe_definition": "Active NSE/BSE equities & indices (1m-1h / tick)",
            "ca_methodology": "TrueData REST unadjusted bars",
            "lifecycle_state": "NOT_CONFIGURED",
        },
    ]
    rows: List[InstitutionalDatasetApproval] = []
    for d in defaults:
        row = db.execute(select(InstitutionalDatasetApproval).where(InstitutionalDatasetApproval.dataset_id == d["dataset_id"])).scalar_one_or_none()
        if row is None:
            row = InstitutionalDatasetApproval(**d)
            db.add(row)
            db.flush()
        _compute_dataset_state_and_gates(db, row)
        rows.append(row)
    db.commit()
    return rows


def serialize_dataset(d: InstitutionalDatasetApproval) -> Dict[str, Any]:
    return {
        "dataset_id": d.dataset_id,
        "dataset_name": d.dataset_name,
        "dataset_version": d.dataset_version,
        "provider_id": d.provider_id,
        "snapshot_id": d.snapshot_id,
        "universe_definition": d.universe_definition,
        "ca_methodology": d.ca_methodology,
        "lifecycle_state": d.lifecycle_state,
        "pit_completeness_score": d.pit_completeness_score,
        "quality_gate_report": d.quality_gate_report or {},
        "blockers": d.blockers or [],
        "approved_by": d.approved_by,
        "approved_at": d.approved_at.isoformat() if d.approved_at else None,
        "approval_notes": d.approval_notes,
        "updated_at": d.updated_at.isoformat() if d.updated_at else None,
    }


def list_institutional_datasets(db: Session) -> Dict[str, Any]:
    rows = db.execute(select(InstitutionalDatasetApproval).order_by(asc(InstitutionalDatasetApproval.dataset_id))).scalars().all()
    if not rows:
        rows = seed_default_institutional_datasets(db)
    else:
        for r in rows:
            _compute_dataset_state_and_gates(db, r)
        db.commit()
    return {
        "total_datasets": len(rows),
        "lifecycle_states": list(DATASET_LIFECYCLE_STATES),
        "datasets": [serialize_dataset(r) for r in rows],
    }


def get_dataset_readiness_detail(db: Session, dataset_id: str) -> Dict[str, Any]:
    list_institutional_datasets(db)
    ds = db.execute(select(InstitutionalDatasetApproval).where(InstitutionalDatasetApproval.dataset_id == dataset_id)).scalar_one_or_none()
    if ds is None:
        raise ValueError(f"Dataset '{dataset_id}' not found.")
    eval_res = _compute_dataset_state_and_gates(db, ds)
    db.commit()
    return {
        **serialize_dataset(ds),
        "eligible_for_promotion": eval_res["eligible_for_promotion"],
        "v2_snapshot_readiness": evaluate_v2_snapshot_readiness(db),
    }


def approve_or_reject_dataset(
    db: Session,
    dataset_id: str,
    decision: str,
    actor_email: str,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    list_institutional_datasets(db)
    ds = db.execute(select(InstitutionalDatasetApproval).where(InstitutionalDatasetApproval.dataset_id == dataset_id)).scalar_one_or_none()
    if ds is None:
        raise ValueError(f"Dataset '{dataset_id}' not found.")

    dec = decision.upper()
    if dec not in ("APPROVED_FOR_RESEARCH", "REJECTED", "SUSPENDED"):
        raise ValueError("Decision must be APPROVED_FOR_RESEARCH, REJECTED, or SUSPENDED.")

    eval_res = _compute_dataset_state_and_gates(db, ds)
    if dec == "APPROVED_FOR_RESEARCH" and not eval_res["eligible_for_promotion"]:
        raise ValueError(f"Cannot promote dataset '{dataset_id}': blockers remain -> {'; '.join(eval_res['blockers'])}")

    ds.lifecycle_state = dec
    ds.approved_by = actor_email
    ds.approved_at = datetime.now(timezone.utc)
    ds.approval_notes = notes
    record_audit_event(
        db,
        action=f"DATASET_{dec}",
        entity_type="institutional_dataset_approval",
        entity_id=dataset_id,
        details={"provider_id": ds.provider_id, "decision": dec, "approved_by": actor_email, "notes": notes},
    )
    db.commit()
    return serialize_dataset(ds)


def get_onboarding_audit_logs(db: Session, limit: int = 80) -> Dict[str, Any]:
    rows = db.execute(select(AuditLog).order_by(desc(AuditLog.created_at)).limit(limit)).scalars().all()
    items = [
        {
            "id": str(r.id),
            "action": r.action,
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
            "details": r.details,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
    return {"total_events": len(items), "events": items}
