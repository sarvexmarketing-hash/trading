"""Phase 16B Honest Initialization & Readiness Verification Runner.

Never simulates provider connectivity, purchases subscriptions, or mints fake V2 snapshots.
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
    DatasetSnapshot,
    HistoricalCandle,
    ResearchExperimentManifest,
    SecurityMaster,
    StrategyResearchRun,
    UnifiedCorporateFundamental,
    UnifiedMarketBar,
)
from app.db.session import SessionLocal
from app.market_data.institutional.acquisition_engine import (
    list_acquisition_jobs,
    list_usage_cost_ledgers,
    ProviderOrchestrator,
    refresh_delisted_recovery_statuses,
)
from app.market_data.institutional.credential_vault import list_vault_summaries, seed_provider_vaults
from app.market_data.institutional.delisted_recovery import evaluate_v2_snapshot_readiness
from app.market_data.institutional.institutional_bridge import resolve_research_series_with_provenance


def main() -> None:
    settings = get_settings()
    assert settings.ALLOW_LIVE_EXECUTION is False, "ALLOW_LIVE_EXECUTION MUST remain False!"

    db = SessionLocal()
    try:
        runs = db.scalar(select(func.count()).select_from(StrategyResearchRun))
        manifests = db.scalar(select(func.count()).select_from(ResearchExperimentManifest))
        v1 = db.execute(select(DatasetSnapshot).where(DatasetSnapshot.snapshot_id == "SNAP-NSE-10Y-YAHOO-V1")).scalar_one()
        isins = db.scalar(select(func.count()).select_from(SecurityMaster).where(SecurityMaster.isin.is_not(None)))

        seed_provider_vaults(db, settings)
        vaults = list_vault_summaries(db)
        usage = list_usage_cost_ledgers(db)
        delisted_v2 = refresh_delisted_recovery_statuses(db)
        jobs = list_acquisition_jobs(db)
        v2_ready = evaluate_v2_snapshot_readiness(db)

        elig_ohlcv = ProviderOrchestrator.select_providers_for_dataset(db, "HISTORICAL_OHLCV")
        bridge_rel = resolve_research_series_with_provenance(db, "RELIANCE", "NSE", "1d")

        unified_bars = db.scalar(select(func.count()).select_from(UnifiedMarketBar)) or 0
        unified_funds = db.scalar(select(func.count()).select_from(UnifiedCorporateFundamental)) or 0
        yahoo_bars = db.scalar(select(func.count()).select_from(HistoricalCandle)) or 0

        print(f"Baseline Intact -> Runs={runs}, Manifests={manifests}, V1={v1.snapshot_id} ({v1.pit_classification}), ISINs={isins}/60")
        print(f"Vaults Seeded -> {len(vaults)} providers | states={ {v['provider_id']: v['provider_state'] for v in vaults} }")
        print(f"Delisted Recovery V2 -> counts={delisted_v2['status_counts']}")
        print(f"Unified Store -> licensed_bars={unified_bars}, fundamentals={unified_funds}, yahoo_bars={yahoo_bars}")
        print(f"V2 Readiness -> {v2_ready['status']} ({v2_ready['gates_passed_count']}/{v2_ready['gates_total']} gates passed)")

        out = {
            "allow_live_execution": settings.ALLOW_LIVE_EXECUTION,
            "engineering_complete": True,
            "data_acquisition_complete": unified_bars > 0,
            "license_verified": any(v["license_approved"] for v in vaults),
            "institutional_dataset_ready": False,
            "preserved": {
                "runs": runs,
                "manifests": manifests,
                "v1_snapshot": v1.snapshot_id,
                "v1_class": v1.pit_classification,
                "isins": isins,
            },
            "vaults": vaults,
            "usage_costs": usage,
            "orchestrator_eligibility_ohlcv": elig_ohlcv,
            "delisted_recovery_v2": delisted_v2,
            "acquisition_jobs": jobs,
            "unified_counts": {
                "unified_licensed_bars": unified_bars,
                "unified_fundamentals": unified_funds,
                "yahoo_delayed_candles": yahoo_bars,
            },
            "bridge_reliance_check": {
                "source_provider": bridge_rel["source_provider"],
                "coverage_status": bridge_rel["coverage_status"],
                "bar_count": bridge_rel["bar_count"],
            },
            "v2_readiness": v2_ready,
        }
        Path("/tmp/phase16b_results.json").write_text(json.dumps(out, indent=2, default=str))
        print("Saved full output to /tmp/phase16b_results.json")
    finally:
        db.close()


if __name__ == "__main__":
    main()
