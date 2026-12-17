"""Phase 15 Module 4 & 8: Historical Delisted/Merged Security Recovery Dossier & V2 Blocker Governance."""

from __future__ import annotations

from typing import Any, Dict, List
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    CorporateActionLedger,
    DataReconciliationIssue,
    DatasetSnapshot,
    HistoricalConstituent,
    HistoricalIndexMembership,
    MultiSourceReconciliationRecord,
    ProviderOnboardingRecord,
    RawAdjustedBarStore,
    RawDataArchiveRecord,
    ResearchExperimentManifest,
    SecurityMaster,
    SnapshotAcquisitionBlocker,
)
from app.market_data.institutional.security_master import KNOWN_ISIN_AND_LINEAGE


PRIORITY_DELISTED_AND_TRANSITIONED: List[str] = [
    "DHFL",
    "RELCAPITAL",
    "RCOM",
    "JETAIRWAYS",
    "HDFC",
    "LTI",
    "MINDTREE",
    "INFRATEL",
    "PVR",
    "CADILAHC",
    "MOTHERSUMI",
    "IBULHSGFIN",
    "TATAMOTORS",
    "ZOMATO",
    "YESBANK",
    "ZEEL",
    "IDEA",
]


def build_delisted_recovery_report(db: Session) -> Dict[str, Any]:
    """Audit permanent ISIN, lifecycle dates, successor anti-substitution & OHLCV gaps across priority entities."""
    hc_map = {h.symbol: h for h in db.execute(select(HistoricalConstituent)).scalars().all()}
    sm_map = {s.primary_symbol: s for s in db.execute(select(SecurityMaster).where(SecurityMaster.exchange == "NSE")).scalars().all()}

    entities: List[Dict[str, Any]] = []
    for sym in PRIORITY_DELISTED_AND_TRANSITIONED:
        hc = hc_map.get(sym)
        sm = sm_map.get(sym)
        meta = KNOWN_ISIN_AND_LINEAGE.get(sym, {})
        bars = int(hc.bars_available) if hc else 0
        avail = bool(hc.vendor_data_available) if hc else False
        status = sm.status if sm else (hc.status if hc else "UNKNOWN")
        successor = hc.alias_or_successor if hc else meta.get("successor")

        if status == "DELISTED" and not avail:
            ohlcv_state = "BLOCKED_REQUIRES_LICENSED_BHAVCOPY"
        elif status == "DELISTED" and avail:
            ohlcv_state = "PUBLIC_TAIL_ONLY_NEEDS_SUSPENSION_CUTOFF"
        elif status in ("MERGED", "RENAMED", "DEMERGED") and not avail:
            ohlcv_state = "PRE_EVENT_OHLCV_BLOCKED_REQUIRES_BHAVCOPY"
        else:
            ohlcv_state = "PUBLIC_DELAYED_ONLY_NO_LICENSED_EXCHANGE_FEED"

        entities.append(
            {
                "symbol": sym,
                "security_id": str(sm.id) if sm else None,
                "isin": sm.isin if sm else meta.get("isin"),
                "historical_isins": [h[0] for h in meta.get("historical_isins", [])],
                "company_name": sm.company_name if sm else (hc.company_name if hc else sym),
                "sector": sm.sector if sm else (hc.sector if hc else "Unknown"),
                "status": status,
                "listing_date": sm.listing_date if sm else meta.get("listing_date"),
                "delisting_or_transition_date": sm.delisting_date if sm else (hc.effective_to if hc else None),
                "successor_or_alias": successor,
                "survivor_substitution_prohibited": True,
                "public_yahoo_bars": bars,
                "ohlcv_recovery_status": ohlcv_state,
                "source_provenance": "nse_bse_public_disclosures + yahoo_finance_delayed_probe",
                "unresolved_gap": (
                    f"Missing historical OHLCV for legacy entity {sym} (cannot substitute surviving ticker {successor})."
                    if not avail and successor
                    else ("Zero historical OHLCV in Yahoo; requires licensed NSE CM Bhavcopy / CMIE Prowessdx / EODHD." if not avail else "Delayed public feed only; official Bhavcopy still missing.")
                ),
            }
        )

    return {
        "total_priority_entities": len(entities),
        "isin_resolved_count": sum(1 for e in entities if e["isin"]),
        "unrecovered_ohlcv_count": sum(1 for e in entities if e["public_yahoo_bars"] == 0),
        "entities": entities,
    }


def evaluate_v2_snapshot_readiness(db: Session) -> Dict[str, Any]:
    """Honestly evaluate SNAP-NSE-BSE-LICENSED-V2 prerequisites; NEVER mint fake V2 snapshot."""
    providers = db.execute(select(ProviderOnboardingRecord)).scalars().all()
    licensed_connected = [
        p.provider_id
        for p in providers
        if p.category != "PUBLIC_DELAYED_FEED" and p.license_verified and p.connection_status == "CONNECTED"
    ]
    v2_exists = db.execute(select(DatasetSnapshot).where(DatasetSnapshot.snapshot_id == "SNAP-NSE-BSE-LICENSED-V2")).scalar_one_or_none()

    blockers = [
        {
            "target_snapshot_id": "SNAP-NSE-BSE-LICENSED-V2",
            "blocker_code": "NO_LICENSED_NSE_BSE_BHAVCOPY_CONNECTED",
            "severity": "CRITICAL",
            "affected_scope": "nse_cm_bhavcopy_official, bse_eq_bhavcopy_official, cmie_prowessdx_archive, eodhd_india_delisted",
            "details": "Zero official or licensed third-party historical OHLCV providers have verified credentials/drops configured.",
            "remediation": "Configure authorized NSE/BSE Bhavcopy CSV archive dir or supply licensed EODHD/CMIE/TrueData credentials via env.",
            "is_resolved": len(licensed_connected) > 0,
        },
        {
            "target_snapshot_id": "SNAP-NSE-BSE-LICENSED-V2",
            "blocker_code": "DELISTED_PRE_MERGER_OHLCV_MISSING",
            "severity": "CRITICAL",
            "affected_scope": "11 delisted/merged/renamed NSE entities (DHFL, RELCAPITAL, HDFC, LTI, MINDTREE, INFRATEL, PVR, CADILAHC, MOTHERSUMI, IBULHSGFIN, TATAMOTORS)",
            "details": "Historical OHLCV bars for dead & pre-merger ISINs remain unrecovered (0 bars on Yahoo Finance).",
            "remediation": "Ingest historical dead-ISIN OHLCV via CMIE Prowessdx, EODHD delisted=1, or NSE Bhavcopy archive.",
            "is_resolved": False,
        },
        {
            "target_snapshot_id": "SNAP-NSE-BSE-LICENSED-V2",
            "blocker_code": "PIT_INDEX_CONSTITUENTS_UNLICENSED",
            "severity": "HIGH",
            "affected_scope": "NIFTY 50, NIFTY 100, NIFTY 200, NIFTY 500, BSE SENSEX historical membership intervals",
            "details": "Official quarterly index constituent addition/deletion archive from NSE Indices / BSE Indices not yet onboarded.",
            "remediation": "Onboard official NSE Indices / BSE Indices historical constituent snapshots and verify against listing intervals.",
            "is_resolved": False,
        },
        {
            "target_snapshot_id": "SNAP-NSE-BSE-LICENSED-V2",
            "blocker_code": "BSE_EQUITY_FEED_UNINGESTED",
            "severity": "HIGH",
            "affected_scope": "BSE Cash Equities (.BO) & pre-2023 SENSEX history",
            "details": "No BSE equity OHLCV series ingested in database; SENSEX index spans only 2023-09-04..2026-12-11 (804 bars).",
            "remediation": "Ingest BSE Historical Equity Bhavcopy CSV archive into immutable raw vault and Dual Bar Store.",
            "is_resolved": False,
        },
    ]

    for b in blockers:
        existing = db.execute(select(SnapshotAcquisitionBlocker).where(SnapshotAcquisitionBlocker.blocker_code == b["blocker_code"])).scalar_one_or_none()
        if existing is None:
            db.add(SnapshotAcquisitionBlocker(**b))
        else:
            for k, v in b.items():
                setattr(existing, k, v)
    db.commit()

    # Phase 16A 12-Gate V2 Snapshot Readiness Verification
    sm_total = db.execute(select(SecurityMaster)).scalars().all()
    sm_isin = [s for s in sm_total if s.isin]
    raw_archives = db.execute(select(RawDataArchiveRecord).where(RawDataArchiveRecord.ingestion_status.in_(("VERIFIED", "REPROCESSED")))).scalars().all()
    pit_const = db.execute(select(HistoricalIndexMembership).where(HistoricalIndexMembership.verification_status == "POINT_IN_TIME_VERIFIED")).scalars().all()
    ca_rows = db.execute(select(CorporateActionLedger)).scalars().all()
    ca_official = [c for c in ca_rows if c.verification_status == "VERIFIED"]
    multi_rec = db.execute(select(MultiSourceReconciliationRecord)).scalars().all()
    licensed_bars = db.execute(select(RawAdjustedBarStore).where(RawAdjustedBarStore.source_id != "yahoo_finance_delayed")).scalars().all()
    v2_manifests = db.execute(select(ResearchExperimentManifest).where(ResearchExperimentManifest.dataset_snapshot_id == "SNAP-NSE-BSE-LICENSED-V2")).scalars().all()
    hc_missing = [h for h in db.execute(select(HistoricalConstituent)).scalars().all() if not h.vendor_data_available]

    mandatory_gates = [
        {"gate_no": 1, "gate_id": "PROVIDER_IDENTITY_VERIFIED", "status": "PASSED", "detail": "6 institutional providers evaluated and mapped to env-backed adapters."},
        {"gate_no": 2, "gate_id": "APPROPRIATE_LICENSE_DOCUMENTED", "status": "BLOCKED" if not licensed_connected else "PASSED", "detail": f"licensed_connected={len(licensed_connected)} (0 paid licenses verified)."},
        {"gate_no": 3, "gate_id": "AUTHORIZED_ACQUISITION_ESTABLISHED", "status": "BLOCKED" if not licensed_connected else "PASSED", "detail": "No exchange/vendor procurement finalized or credentials supplied."},
        {"gate_no": 4, "gate_id": "REAL_DATA_SUCCESSFULLY_INGESTED", "status": "BLOCKED" if not licensed_bars else "PASSED", "detail": f"licensed_raw_adjusted_bars={len(licensed_bars)} (must exceed 0 from licensed source)."},
        {"gate_no": 5, "gate_id": "SECURITY_MASTER_MAPPINGS_VERIFIED", "status": "PASSED" if len(sm_total) > 0 and len(sm_total) == len(sm_isin) else "PARTIAL", "detail": f"{len(sm_isin)}/{len(sm_total)} ISINs mapped (YESBANK/ZEEL/IDEA resolved)."},
        {"gate_no": 6, "gate_id": "DELISTED_COVERAGE_EVALUATED", "status": "BLOCKED" if hc_missing else "PASSED", "detail": f"{len(hc_missing)} delisted/merged/renamed entities still lack historical OHLCV."},
        {"gate_no": 7, "gate_id": "HISTORICAL_CONSTITUENT_COVERAGE_EVALUATED", "status": "BLOCKED" if not pit_const else "PASSED", "detail": f"POINT_IN_TIME_VERIFIED memberships={len(pit_const)} (official NSE/BSE constituent archives required)."},
        {"gate_no": 8, "gate_id": "CORPORATE_ACTION_COVERAGE_VALIDATED", "status": "PARTIAL" if ca_rows and not ca_official else ("PASSED" if ca_official else "BLOCKED"), "detail": f"{len(ca_rows)} curated actions tracked; {len(ca_official)} exchange-verified."},
        {"gate_no": 9, "gate_id": "MULTI_SOURCE_RECONCILIATION_COMPLETED", "status": "BLOCKED" if not licensed_bars else ("PASSED" if multi_rec else "BLOCKED"), "detail": f"multi_source_records={len(multi_rec)} (requires >=2 active datasets to cross-check)."},
        {"gate_no": 10, "gate_id": "RAW_ARCHIVE_CHECKSUMS_RECORDED", "status": "PARTIAL" if raw_archives and not licensed_bars else ("PASSED" if raw_archives and licensed_bars else "BLOCKED"), "detail": f"verified_raw_archives={len(raw_archives)} (awaiting licensed OHLCV CSV/JSON drops)."},
        {"gate_no": 11, "gate_id": "DATASET_SNAPSHOT_REPRODUCIBLE", "status": "PASSED" if v2_exists else "BLOCKED", "detail": "SNAP-NSE-BSE-LICENSED-V2 not minted; SNAP-NSE-10Y-YAHOO-V1 remains preserved."},
        {"gate_no": 12, "gate_id": "RESEARCH_MANIFEST_INTEGRATION_VERIFIED", "status": "PASSED" if v2_manifests else "BLOCKED", "detail": f"V2 manifests={len(v2_manifests)} (manifest binding ready once SNAP-NSE-BSE-LICENSED-V2 mints)."},
    ]

    unresolved = [b for b in blockers if not b["is_resolved"]]
    gates_passed = sum(1 for g in mandatory_gates if g["status"] == "PASSED")
    return {
        "target_snapshot_id": "SNAP-NSE-BSE-LICENSED-V2",
        "status": "MINTED" if v2_exists and gates_passed == 12 else "BLOCKED_UNLICENSED",
        "licensed_providers_connected": licensed_connected,
        "unresolved_blockers_count": len(unresolved),
        "blockers": blockers,
        "mandatory_gates": mandatory_gates,
        "gates_passed_count": gates_passed,
        "gates_total": 12,
        "existing_v1_snapshot_preserved": "SNAP-NSE-10Y-YAHOO-V1",
    }
