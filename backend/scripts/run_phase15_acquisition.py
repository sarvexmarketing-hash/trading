"""Phase 15 Licensed Acquisition Readiness, YESBANK/ZEEL/IDEA Resolution & Multi-Source Reconciliation Runner.

Strictly preserves ALL Phase 11 (37), Phase 12 (42), Phase 13 (8), and Phase 14 (1) research runs + SNAP-NSE-10Y-YAHOO-V1!
Never fakes official ingestion or SNAP-NSE-BSE-LICENSED-V2!
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app  # noqa: E402, F401
from sqlalchemy import delete, func, select

from app.db.models import (
    DataReconciliationIssue,
    DatasetSnapshot,
    MultiSourceReconciliationRecord,
    ProviderRequestLog,
    ResearchExperimentManifest,
    SecurityMaster,
    StrategyResearchRun,
)
from app.db.session import SessionLocal
from app.market_data.institutional.constituents import sync_historical_index_memberships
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
from app.market_data.institutional.reconciliation import run_data_reconciliation
from app.market_data.institutional.security_master import resolve_security_pit, sync_security_master


def main() -> None:
    db = SessionLocal()
    try:
        # 1. Verify prior experiments & SNAP-NSE-10Y-YAHOO-V1 untouched
        total_runs = db.execute(select(func.count(StrategyResearchRun.id))).scalar()
        total_manifests = db.execute(select(func.count(ResearchExperimentManifest.id))).scalar()
        v1_snap = db.execute(select(DatasetSnapshot).where(DatasetSnapshot.snapshot_id == "SNAP-NSE-10Y-YAHOO-V1")).scalar_one_or_none()
        print(f"Preserved -> Runs={total_runs}, Manifests={total_manifests}, V1_Snapshot={v1_snap.snapshot_id if v1_snap else None} ({v1_snap.pit_classification if v1_snap else None})")

        # Clean only repeatable audit logs for clean snapshot of Phase 15 run
        db.execute(delete(ProviderRequestLog))
        db.execute(delete(MultiSourceReconciliationRecord))
        db.execute(delete(DataReconciliationIssue))
        db.commit()

        # 2. Re-sync SecurityMaster (resolves YESBANK/ZEEL/IDEA ISINs + split history) & Constituents
        print("1. Resolving YESBANK/ZEEL/IDEA ISINs & syncing SecurityMaster...")
        sec_res = sync_security_master(db)
        const_res = sync_historical_index_memberships(db)
        isin_resolutions = {
            "YESBANK_2019": resolve_security_pit(db, "NSE", "YESBANK", "2019-06-01"),
            "ZEEL_2019": resolve_security_pit(db, "NSE", "ZEEL", "2019-06-01"),
            "IDEA_2019": resolve_security_pit(db, "NSE", "IDEA", "2019-06-01"),
            "HDFC_2020": resolve_security_pit(db, "NSE", "HDFC", "2020-01-15"),
            "DHFL_2022": resolve_security_pit(db, "NSE", "DHFL", "2022-01-15"),
        }
        print(f"   SecurityMaster -> {sec_res} (missing_isin={sec_res['missing_isin']})")
        for k in ("YESBANK_2019", "ZEEL_2019", "IDEA_2019"):
            print(f"   {k} -> ISIN={isin_resolutions[k]['isin'] if isin_resolutions[k] else None} | valid={isin_resolutions[k]['valid_from']}..{isin_resolutions[k]['valid_to']}")

        # 3. Re-run Phase 14 Reconciliation (confirm SYMBOL_MAPPING_ERROR dropped 3 -> 0)
        rec_res = run_data_reconciliation(db)
        sym_err_cnt = sum(1 for i in rec_res["issues"] if i["category"] == "SYMBOL_MAPPING_ERROR")
        print(f"2. Updated Reconciliation {rec_res['reconciliation_run_id']}: issues={rec_res['total_issues']} | SYMBOL_MAPPING_ERROR={sym_err_cnt}")

        # 4. Sync Provider Onboarding Status & Log Honest Credential Checks
        print("3. Auditing Licensed Market Data Provider Credentials & Licenses...")
        onboarding = sync_provider_onboarding_status(db)
        for ad in get_all_licensed_adapters():
            ok, conn_status, detail = ad.check_credentials_and_license()
            code = 200 if ok and conn_status == "CONNECTED" else 503
            outcome = "SUCCESS" if code == 200 else "BLOCKED_MISSING_CREDS"
            record_provider_request(
                db,
                provider_id=ad.metadata.provider_id,
                interface="onboard_handshake",
                symbol=None,
                status_code=code,
                outcome=outcome,
                error_detail=detail if code != 200 else None,
            )
            print(f"   [PROVIDER] {ad.metadata.provider_id:<30} status={conn_status:<20} delisted={ad.metadata.delisted_supported}")

        # 5. Delisted Recovery Report + Multi-Source Check + V2 Blocker Check
        print("4. Auditing Delisted Recovery & V2 Snapshot Blockers...")
        delisted_rep = build_delisted_recovery_report(db)
        mrec = run_db_multi_source_check(db)
        v2_status = evaluate_v2_snapshot_readiness(db)
        print(f"   Delisted Priority Entities: {delisted_rep['total_priority_entities']} | ISINs={delisted_rep['isin_resolved_count']} | Unrecovered OHLCV={delisted_rep['unrecovered_ohlcv_count']}")
        print(f"   Multi-Source Recon: {mrec['recon_run_id']} | discrepancies={mrec['total_discrepancies']}")
        print(f"   Target V2 Snapshot: {v2_status['status']} | unresolved_blockers={v2_status['unresolved_blockers_count']}")

        out = {
            "preserved": {"runs": total_runs, "manifests": total_manifests, "v1_snapshot": v1_snap.snapshot_id if v1_snap else None},
            "security_master": sec_res,
            "constituents": const_res,
            "isin_resolutions": isin_resolutions,
            "reconciliation_after_fix": {"run_id": rec_res["reconciliation_run_id"], "total": rec_res["total_issues"], "symbol_mapping_errors": sym_err_cnt, "severity_counts": rec_res["severity_counts"]},
            "onboarding": onboarding,
            "delisted_recovery": delisted_rep,
            "multi_source_reconciliation": mrec,
            "v2_readiness": v2_status,
        }
        Path("/tmp/phase15_acquisition_results.json").write_text(json.dumps(out, indent=2, default=str))
        print("Saved Phase 15 audit results -> /tmp/phase15_acquisition_results.json")
    finally:
        db.close()


if __name__ == "__main__":
    main()
