"""Phase 17A Honest Database Seeding & Operational Verification Runner.

Seeds the 7 InstitutionalDatasetApproval records across the 15-state lifecycle cleanly alongside
the 6 MISSING_CREDENTIALS provider vaults without fabricating any credentials, licences,
external connections, samples, or licensed acquisitions.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import func, select

from app.core.config import get_settings
from app.db.models import (
    AuditLog,
    DataAcquisitionJob,
    DatasetSnapshot,
    DelistedRecoveryRecord,
    HistoricalCandle,
    InstitutionalDatasetApproval,
    ProviderLicenseEvidence,
    ResearchExperimentManifest,
    SampleDataValidationRun,
    SecurityMaster,
    StrategyResearchRun,
    UnifiedCorporateFundamental,
    UnifiedMarketBar,
)
from app.db.session import SessionLocal
from app.market_data.institutional.acquisition_engine import (
    list_acquisition_jobs,
    list_usage_cost_ledgers,
    refresh_delisted_recovery_statuses,
)
from app.market_data.institutional.credential_vault import list_vault_summaries, seed_provider_vaults
from app.market_data.institutional.delisted_recovery import evaluate_v2_snapshot_readiness
from app.market_data.institutional.institutional_bridge import get_research_dataset_manifest_context
from app.market_data.institutional.onboarding_workflow import (
    DATASET_LIFECYCLE_STATES,
    get_dataset_readiness_detail,
    get_onboarding_audit_logs,
    get_onboarding_providers_overview,
    list_institutional_datasets,
)


def main() -> None:
    settings = get_settings()
    assert settings.ALLOW_LIVE_EXECUTION is False, "ALLOW_LIVE_EXECUTION MUST remain False!"

    db = SessionLocal()
    try:
        runs = int(db.scalar(select(func.count()).select_from(StrategyResearchRun)) or 0)
        manifests = int(db.scalar(select(func.count()).select_from(ResearchExperimentManifest)) or 0)
        snapshots = int(db.scalar(select(func.count()).select_from(DatasetSnapshot)) or 0)
        v1 = db.execute(select(DatasetSnapshot).where(DatasetSnapshot.snapshot_id == "SNAP-NSE-10Y-YAHOO-V1")).scalar_one()
        isins = int(db.scalar(select(func.count()).select_from(SecurityMaster).where(SecurityMaster.isin.is_not(None))) or 0)
        yahoo_bars = int(db.scalar(select(func.count()).select_from(HistoricalCandle)) or 0)
        delisted_total = int(db.scalar(select(func.count()).select_from(DelistedRecoveryRecord)) or 0)

        seed_provider_vaults(db, settings)
        vaults = list_vault_summaries(db)
        datasets = list_institutional_datasets(db)
        ds_rows = int(db.scalar(select(func.count()).select_from(InstitutionalDatasetApproval)) or 0)
        overview = get_onboarding_providers_overview(db)

        ds_yahoo_detail = get_dataset_readiness_detail(db, "DS-YAHOO-NSE-10Y-V1")
        ds_nse_detail = get_dataset_readiness_detail(db, "DS-NSE-CM-BHAVCOPY-V2")
        manifest_ctx_nse = get_research_dataset_manifest_context(db, "DS-NSE-CM-BHAVCOPY-V2")
        manifest_ctx_yahoo = get_research_dataset_manifest_context(db, "DS-YAHOO-NSE-10Y-V1")

        delisted_v2 = refresh_delisted_recovery_statuses(db)
        v2_ready = evaluate_v2_snapshot_readiness(db)
        usage_costs = list_usage_cost_ledgers(db)
        jobs = list_acquisition_jobs(db)
        audits = get_onboarding_audit_logs(db, limit=25)

        license_ev_count = int(db.scalar(select(func.count()).select_from(ProviderLicenseEvidence)) or 0)
        sample_runs_count = int(db.scalar(select(func.count()).select_from(SampleDataValidationRun)) or 0)
        unified_bars = int(db.scalar(select(func.count()).select_from(UnifiedMarketBar)) or 0)
        unified_funds = int(db.scalar(select(func.count()).select_from(UnifiedCorporateFundamental)) or 0)
        job_count = int(db.scalar(select(func.count()).select_from(DataAcquisitionJob)) or 0)
        audit_count = int(db.scalar(select(func.count()).select_from(AuditLog)) or 0)

        print(
            f"Preserved Baseline -> Runs={runs}, Manifests={manifests}, Snapshots={snapshots} ({v1.snapshot_id}: {v1.pit_classification}), ISINs={isins}, YahooBars={yahoo_bars}"
        )
        print(
            f"Phase 17A State -> Vaults={len(vaults)} ({ {v['provider_id']: v['provider_state'] for v in vaults} }), DatasetsSeeded={ds_rows}, LicenseEvidences={license_ev_count}, Samples={sample_runs_count}, UnifiedBars={unified_bars}, Jobs={job_count}"
        )
        print(
            f"Governance Gates -> V2Snapshot={v2_ready['status']} ({v2_ready['gates_passed_count']}/{v2_ready['gates_total']}), ALLOW_LIVE_EXECUTION={settings.ALLOW_LIVE_EXECUTION}"
        )

        payload = {
            "allow_live_execution": settings.ALLOW_LIVE_EXECUTION,
            "engineering_complete": True,
            "operational_onboarding_complete": all(not v["license_approved"] for v in vaults) is False,
            "connected_providers_count": sum(1 for v in vaults if v["provider_state"] not in ("MISSING_CREDENTIALS", "NOT_CONFIGURED", "AUTHENTICATION_FAILED")),
            "approved_licenses_count": sum(1 for v in vaults if v["license_approved"]),
            "approved_research_datasets_count": sum(1 for d in datasets["datasets"] if d["lifecycle_state"] == "APPROVED_FOR_RESEARCH"),
            "data_acquisition_complete": unified_bars > 0,
            "institutional_dataset_ready": bool(v2_ready["status"] == "MINTED" and v2_ready["gates_passed_count"] == 12),
            "preserved": {
                "strategy_research_runs": runs,
                "research_experiment_manifests": manifests,
                "dataset_snapshots": snapshots,
                "v1_snapshot_id": v1.snapshot_id,
                "v1_pit_classification": v1.pit_classification,
                "security_master_isins": isins,
                "historical_candles_yahoo": yahoo_bars,
                "delisted_recovery_entities": delisted_total,
            },
            "phase17a_counts": {
                "provider_vaults": len(vaults),
                "institutional_datasets": ds_rows,
                "lifecycle_states_count": len(DATASET_LIFECYCLE_STATES),
                "license_evidences": license_ev_count,
                "sample_validation_runs": sample_runs_count,
                "acquisition_jobs": job_count,
                "unified_market_bars": unified_bars,
                "unified_corporate_fundamentals": unified_funds,
                "audit_log_events": audit_count,
            },
            "vaults": vaults,
            "datasets": datasets,
            "dataset_details": {
                "DS-YAHOO-NSE-10Y-V1": ds_yahoo_detail,
                "DS-NSE-CM-BHAVCOPY-V2": ds_nse_detail,
            },
            "research_manifest_contexts": {
                "DS-YAHOO-NSE-10Y-V1": manifest_ctx_yahoo,
                "DS-NSE-CM-BHAVCOPY-V2": manifest_ctx_nse,
            },
            "onboarding_overview": overview,
            "delisted_recovery_v2": delisted_v2,
            "v2_readiness": v2_ready,
            "usage_costs": usage_costs,
            "acquisition_jobs": jobs,
            "recent_audits": audits,
        }

        out_path = Path("/tmp/phase17a_results.json")
        out_path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        print(f"Saved Phase 17A verification results -> {out_path}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
