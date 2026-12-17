"""Phase 16A Module 2: Vendor Procurement & Quotation Registry (Zero Secrets, Zero Fabricated Quotes)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from app.db.models import VendorProcurementRecord

PROCUREMENT_WORKFLOW_STATES = (
    "NOT_CONTACTED",
    "INFORMATION_REQUESTED",
    "QUOTATION_RECEIVED",
    "SAMPLE_RECEIVED",
    "SAMPLE_VALIDATION",
    "LEGAL_REVIEW",
    "APPROVED",
    "REJECTED",
    "DEFERRED",
)

APPROVAL_STATES = (
    "AWAITING_OWNER_DECISION",
    "PENDING",
    "APPROVED",
    "REJECTED",
    "DEFERRED",
)

FORBIDDEN_SECRET_KEYS = {
    "api_key",
    "access_token",
    "password",
    "secret",
    "api_secret",
    "token",
    "private_key",
}


def seed_default_procurement_records(db: Session) -> List[Dict[str, Any]]:
    """Seed initial NOT_CONTACTED procurement workflow rows with zero fabricated quotes/contacts."""
    defaults = [
        {
            "procurement_code": "PROC-NSE-DA-01",
            "provider_id": "nse_data_analytics",
            "provider_name": "NSE Data & Analytics Ltd / NSE Indices Ltd",
            "contact_status": "NOT_CONTACTED",
            "inquiry_date": None,
            "requested_products": ["NSE CM Historical UDiFF Bhavcopy (10Y+)", "NSE Corporate Actions", "NIFTY 50/100/200/500 Historical Constituents"],
            "requested_historical_period": "2010-01-01 to present (minimum 10Y)",
            "requested_exchanges": ["NSE"],
            "requested_sample": True,
            "quotation_received": False,
            "cost_currency": "INR",
            "one_time_cost": None,
            "monthly_recurring_cost": None,
            "annual_cost": None,
            "taxes": "REQUIRES_VENDOR_CONFIRMATION",
            "additional_charges": "REQUIRES_VENDOR_CONFIRMATION (verify separate NSE Indices vs NSE Data & Analytics contracts)",
            "contract_duration": "REQUIRES_VENDOR_CONFIRMATION",
            "usage_rights": "Private internal quantitative research & paper trading only (non-display/non-redistribution)",
            "retention_terms": "REQUIRES_VENDOR_CONFIRMATION",
            "renewal_terms": "REQUIRES_VENDOR_CONFIRMATION",
            "approval_status": "AWAITING_OWNER_DECISION",
            "notes": "Owner action required before inquiry: confirm target budget tier & entity status.",
        },
        {
            "procurement_code": "PROC-BSE-IN-01",
            "provider_id": "bse_india",
            "provider_name": "BSE Limited / Asia Index Pvt. Ltd.",
            "contact_status": "NOT_CONTACTED",
            "inquiry_date": None,
            "requested_products": ["BSE Equity Historical Bhavcopy (10Y+)", "BSE Corporate Actions", "SENSEX / BSE 500 Historical Constituents"],
            "requested_historical_period": "2010-01-01 to present",
            "requested_exchanges": ["BSE"],
            "requested_sample": True,
            "quotation_received": False,
            "cost_currency": "INR",
            "one_time_cost": None,
            "monthly_recurring_cost": None,
            "annual_cost": None,
            "taxes": "REQUIRES_VENDOR_CONFIRMATION",
            "additional_charges": "REQUIRES_VENDOR_CONFIRMATION",
            "contract_duration": "REQUIRES_VENDOR_CONFIRMATION",
            "usage_rights": "Private internal quantitative research only",
            "retention_terms": "REQUIRES_VENDOR_CONFIRMATION",
            "renewal_terms": "REQUIRES_VENDOR_CONFIRMATION",
            "approval_status": "AWAITING_OWNER_DECISION",
            "notes": "Covers BSE_EQUITY_FEED_UNINGESTED gap; awaiting owner priority decision.",
        },
        {
            "procurement_code": "PROC-CMIE-PDX-01",
            "provider_id": "cmie_prowessdx",
            "provider_name": "CMIE Prowessdx",
            "contact_status": "NOT_CONTACTED",
            "inquiry_date": None,
            "requested_products": ["CMIE Prowessdx Survivorship-Free Corporate, Fundamental & Daily Market Export"],
            "requested_historical_period": "2005-01-01 to present (delisted + merged + fundamentals)",
            "requested_exchanges": ["NSE", "BSE"],
            "requested_sample": True,
            "quotation_received": False,
            "cost_currency": "INR",
            "one_time_cost": None,
            "monthly_recurring_cost": None,
            "annual_cost": None,
            "taxes": "REQUIRES_VENDOR_CONFIRMATION",
            "additional_charges": "REQUIRES_VENDOR_CONFIRMATION",
            "contract_duration": "Annual institutional license (REQUIRES_VENDOR_CONFIRMATION)",
            "usage_rights": "Supplementary research & historical corporate-lineage reconstruction",
            "retention_terms": "REQUIRES_VENDOR_CONFIRMATION",
            "renewal_terms": "REQUIRES_VENDOR_CONFIRMATION",
            "approval_status": "AWAITING_OWNER_DECISION",
            "notes": "Evaluate private research eligibility and cost against NSE direct Bhavcopy + EODHD.",
        },
        {
            "procurement_code": "PROC-KITE-01",
            "provider_id": "zerodha_kite_connect",
            "provider_name": "Zerodha Kite Connect API",
            "contact_status": "NOT_CONTACTED",
            "inquiry_date": None,
            "requested_products": ["Kite Connect Plan (Active NSE/BSE Historical Intraday/EOD + WebSocket)"],
            "requested_historical_period": "Active instruments multi-year intraday & EOD",
            "requested_exchanges": ["NSE", "BSE"],
            "requested_sample": False,
            "quotation_received": False,
            "cost_currency": "INR",
            "one_time_cost": 0.0,
            "monthly_recurring_cost": 500.0,
            "annual_cost": 6000.0,
            "taxes": "18% GST extra (REQUIRES_VENDOR_CONFIRMATION on invoice)",
            "additional_charges": "Published retail tier only; does NOT solve delisted or PIT index gaps.",
            "contract_duration": "Monthly recurring",
            "usage_rights": "Personal/single-developer API research & paper-trading simulation (non-redistribution)",
            "retention_terms": "Local caching permitted per docs; commercial entity terms require review",
            "renewal_terms": "Monthly auto-renewal / brokerage waiver eligibility",
            "approval_status": "AWAITING_OWNER_DECISION",
            "notes": "Published Connect tier price verified; zero paid app activated without owner approval.",
        },
        {
            "procurement_code": "PROC-TRUEDATA-01",
            "provider_id": "truedata",
            "provider_name": "TrueData Financial Information Pvt. Ltd.",
            "contact_status": "NOT_CONTACTED",
            "inquiry_date": None,
            "requested_products": ["Market Data REST + WebSocket API (NSE/BSE Equities + Extended Intraday History Add-on)"],
            "requested_historical_period": "Extended intraday + 10Y+ daily",
            "requested_exchanges": ["NSE", "BSE"],
            "requested_sample": True,
            "quotation_received": False,
            "cost_currency": "INR",
            "one_time_cost": None,
            "monthly_recurring_cost": None,
            "annual_cost": None,
            "taxes": "REQUIRES_VENDOR_CONFIRMATION",
            "additional_charges": "Statutory NSE/BSE exchange compliance fees + External API/Extended History charges REQUIRES_VENDOR_CONFIRMATION",
            "contract_duration": "REQUIRES_VENDOR_CONFIRMATION",
            "usage_rights": "Verify private quant research API license (distinct from Velocity desktop plugin)",
            "retention_terms": "REQUIRES_VENDOR_CONFIRMATION",
            "renewal_terms": "REQUIRES_VENDOR_CONFIRMATION",
            "approval_status": "AWAITING_OWNER_DECISION",
            "notes": "Sandbox & formal written quote needed to confirm delisted equity & commercial API terms.",
        },
        {
            "procurement_code": "PROC-EODHD-01",
            "provider_id": "eodhd",
            "provider_name": "EOD Historical Data (EODHD)",
            "contact_status": "NOT_CONTACTED",
            "inquiry_date": None,
            "requested_products": ["EOD Historical Data / All-In-One Plan (`delisted=1` NSE/BSE probe)"],
            "requested_historical_period": "Available ~6-7y NSE/BSE delisted & active history",
            "requested_exchanges": ["NSE", "BSE"],
            "requested_sample": True,
            "quotation_received": False,
            "cost_currency": "USD",
            "one_time_cost": 0.0,
            "monthly_recurring_cost": None,
            "annual_cost": None,
            "taxes": "REQUIRES_VENDOR_CONFIRMATION",
            "additional_charges": "Published retail/commercial tiers USD 19.99–99.99/mo; exact retention & Indian corporate action completeness unverified",
            "contract_duration": "Monthly / Annual SaaS subscription",
            "usage_rights": "Verify post-cancellation local archive retention rights",
            "retention_terms": "REQUIRES_VENDOR_CONFIRMATION",
            "renewal_terms": "Monthly / Annual",
            "approval_status": "AWAITING_OWNER_DECISION",
            "notes": "Do NOT enter USD plan cost as quotation until owner selects exact tier or vendor confirms extended retention.",
        },
    ]

    for row in defaults:
        existing = db.execute(
            select(VendorProcurementRecord).where(VendorProcurementRecord.procurement_code == row["procurement_code"])
        ).scalar_one_or_none()
        if existing is None:
            db.add(VendorProcurementRecord(**row))
    db.commit()
    return list_procurement_records(db)["records"]


def _reject_secret_keys(payload: Dict[str, Any]) -> None:
    lowered = {str(k).strip().lower() for k in payload.keys()}
    overlap = lowered & FORBIDDEN_SECRET_KEYS
    if overlap:
        raise ValueError(f"Procurement records MUST NOT store credentials or secrets: {sorted(overlap)}")


def upsert_procurement_record(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Create or update a vendor procurement/quotation record manually without fabricating data or storing secrets."""
    _reject_secret_keys(payload)
    status = str(payload.get("contact_status", "NOT_CONTACTED")).upper()
    if status not in PROCUREMENT_WORKFLOW_STATES:
        raise ValueError(f"Invalid procurement contact_status '{status}'. Allowed: {PROCUREMENT_WORKFLOW_STATES}")

    approval = str(payload.get("approval_status", "AWAITING_OWNER_DECISION")).upper()
    if approval not in APPROVAL_STATES:
        raise ValueError(f"Invalid approval_status '{approval}'. Allowed: {APPROVAL_STATES}")

    code = payload.get("procurement_code") or f"PROC-{uuid.uuid4().hex[:8].upper()}"
    existing = db.execute(
        select(VendorProcurementRecord).where(VendorProcurementRecord.procurement_code == code)
    ).scalar_one_or_none()

    fields = {
        "procurement_code": code,
        "provider_id": str(payload["provider_id"]).strip().lower(),
        "provider_name": str(payload["provider_name"]).strip(),
        "contact_status": status,
        "inquiry_date": payload.get("inquiry_date"),
        "requested_products": list(payload.get("requested_products") or []),
        "requested_historical_period": str(payload.get("requested_historical_period") or "REQUIRES_SPECIFICATION"),
        "requested_exchanges": list(payload.get("requested_exchanges") or ["NSE"]),
        "requested_sample": bool(payload.get("requested_sample", False)),
        "quotation_received": bool(payload.get("quotation_received", False)),
        "cost_currency": str(payload.get("cost_currency", "INR")).upper(),
        "one_time_cost": float(payload["one_time_cost"]) if payload.get("one_time_cost") is not None else None,
        "monthly_recurring_cost": float(payload["monthly_recurring_cost"]) if payload.get("monthly_recurring_cost") is not None else None,
        "annual_cost": float(payload["annual_cost"]) if payload.get("annual_cost") is not None else None,
        "taxes": payload.get("taxes"),
        "additional_charges": payload.get("additional_charges"),
        "contract_duration": payload.get("contract_duration"),
        "usage_rights": payload.get("usage_rights"),
        "retention_terms": payload.get("retention_terms"),
        "renewal_terms": payload.get("renewal_terms"),
        "approval_status": approval,
        "notes": payload.get("notes"),
    }
    if existing is None:
        rec = VendorProcurementRecord(**fields)
        db.add(rec)
    else:
        for k, v in fields.items():
            setattr(existing, k, v)
        rec = existing
    db.commit()
    db.refresh(rec)
    return _serialize_proc(rec)


def _serialize_proc(r: VendorProcurementRecord) -> Dict[str, Any]:
    return {
        "id": str(r.id),
        "procurement_code": r.procurement_code,
        "provider_id": r.provider_id,
        "provider_name": r.provider_name,
        "contact_status": r.contact_status,
        "inquiry_date": r.inquiry_date,
        "requested_products": r.requested_products,
        "requested_historical_period": r.requested_historical_period,
        "requested_exchanges": r.requested_exchanges,
        "requested_sample": r.requested_sample,
        "quotation_received": r.quotation_received,
        "cost_currency": r.cost_currency,
        "one_time_cost": r.one_time_cost,
        "monthly_recurring_cost": r.monthly_recurring_cost,
        "annual_cost": r.annual_cost,
        "taxes": r.taxes,
        "additional_charges": r.additional_charges,
        "contract_duration": r.contract_duration,
        "usage_rights": r.usage_rights,
        "retention_terms": r.retention_terms,
        "renewal_terms": r.renewal_terms,
        "approval_status": r.approval_status,
        "notes": r.notes,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }


def list_procurement_records(db: Session, provider_id: Optional[str] = None) -> Dict[str, Any]:
    stmt = select(VendorProcurementRecord).order_by(asc(VendorProcurementRecord.procurement_code))
    if provider_id:
        stmt = stmt.where(VendorProcurementRecord.provider_id == provider_id)
    rows = db.execute(stmt).scalars().all()
    by_status: Dict[str, int] = {}
    for r in rows:
        by_status[r.contact_status] = by_status.get(r.contact_status, 0) + 1
    return {
        "total_records": len(rows),
        "workflow_states": list(PROCUREMENT_WORKFLOW_STATES),
        "status_counts": by_status,
        "records": [_serialize_proc(r) for r in rows],
    }
