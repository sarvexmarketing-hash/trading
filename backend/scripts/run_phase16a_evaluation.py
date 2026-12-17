"""Phase 16A Deterministic Evaluation, Procurement Seeding & Multi-Category Coverage Benchmark Runner.

Preserves all Phase 11-15 records and never mints fake licensed snapshots or quotes.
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
from app.db.models import DatasetSnapshot, ResearchExperimentManifest, SecurityMaster, StrategyResearchRun
from app.db.session import SessionLocal
from app.market_data.institutional.coverage_benchmark import run_provider_coverage_benchmark
from app.market_data.institutional.delisted_recovery import evaluate_v2_snapshot_readiness
from app.market_data.institutional.licensed_adapters import get_all_licensed_adapters, sync_provider_onboarding_status
from app.market_data.institutional.procurement_registry import list_procurement_records, seed_default_procurement_records
from app.market_data.institutional.provider_comparison import build_provider_comparison_report, sync_provider_evaluations


def main() -> None:
    settings = get_settings()
    assert settings.ALLOW_LIVE_EXECUTION is False, "ALLOW_LIVE_EXECUTION must remain False!"

    db = SessionLocal()
    try:
        # 1. Verify intact historical baseline
        runs_count = db.scalar(select(func.count()).select_from(StrategyResearchRun))
        manifests_count = db.scalar(select(func.count()).select_from(ResearchExperimentManifest))
        v1 = db.execute(select(DatasetSnapshot).where(DatasetSnapshot.snapshot_id == "SNAP-NSE-10Y-YAHOO-V1")).scalar_one()
        sm_count = db.scalar(select(func.count()).select_from(SecurityMaster))
        sm_isin = db.scalar(select(func.count()).select_from(SecurityMaster).where(SecurityMaster.isin.is_not(None)))

        print(f"Baseline Preserved -> Runs={runs_count}, Manifests={manifests_count}, V1={v1.snapshot_id} ({v1.pit_classification}), SM={sm_isin}/{sm_count} ISINs")

        # 2. Persist Provider Evaluations & Default Procurement Registry
        sync_provider_evaluations(db)
        comparison = build_provider_comparison_report(db)
        seed_default_procurement_records(db)
        procurement = list_procurement_records(db)
        sync_provider_onboarding_status(db)

        # 3. Execute Multi-Category Coverage Benchmark (A..J) across Yahoo baseline + all 6 candidates
        benchmarks = {}
        for pid in (
            "yahoo_finance_delayed",
            "nse_data_analytics",
            "bse_india",
            "zerodha_kite_connect",
            "truedata",
            "cmie_prowessdx",
            "eodhd",
        ):
            benchmarks[pid] = run_provider_coverage_benchmark(db, provider_id=pid, persist=True)
            print(f"Benchmark -> {benchmarks[pid]['provenance_summary']}")

        # 4. Evaluate 12-Gate Adapter Capabilities & V2 Readiness
        adapters = [ad.get_capability_profile() for ad in get_all_licensed_adapters(settings)]
        v2 = evaluate_v2_snapshot_readiness(db)
        print(f"V2 Snapshot -> {v2['status']} | gates_passed={v2['gates_passed_count']}/{v2['gates_total']} | blockers={v2['unresolved_blockers_count']}")

        out = {
            "allow_live_execution": settings.ALLOW_LIVE_EXECUTION,
            "baseline_preserved": {
                "runs": runs_count,
                "manifests": manifests_count,
                "v1_snapshot": v1.snapshot_id,
                "v1_classification": v1.pit_classification,
                "security_master_total": sm_count,
                "security_master_isin": sm_isin,
            },
            "comparison": comparison,
            "procurement": procurement,
            "benchmarks": benchmarks,
            "adapter_capabilities": adapters,
            "v2_readiness": v2,
        }
        Path("/tmp/phase16a_results.json").write_text(json.dumps(out, indent=2, default=str))
        print("Saved full output to /tmp/phase16a_results.json")
    finally:
        db.close()


if __name__ == "__main__":
    main()
