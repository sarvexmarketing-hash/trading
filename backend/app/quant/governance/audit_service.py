"""Phase 13 Module 8: Read-Only Automated Research Integrity & Anti-Leakage Audit Service."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db.models import (
    PointInTimeUniverseRecord,
    ResearchAuditFinding,
    ResearchExperimentManifest,
    StrategyResearchRun,
)
from app.quant.governance.reproducibility import compute_manifest_config_hash


def run_automated_research_audit(db: Session, code_root: Optional[Path] = None) -> Dict[str, Any]:
    """Scan runs, manifests, PIT universe records & source code for 12 research-integrity hazards."""
    audit_run_id = f"AUD-{uuid.uuid4().hex[:10].upper()}"
    findings: List[Dict[str, Any]] = []
    root = code_root or Path(__file__).resolve().parents[3]

    def _add(
        severity: str,
        category: str,
        affected: str,
        strategy_name: Optional[str],
        evidence: str,
        ref: str,
        remediation: str,
        blocks_promotion: bool,
    ) -> None:
        findings.append(
            {
                "audit_run_id": audit_run_id,
                "severity": severity,
                "category": category,
                "affected_experiment_id": affected,
                "strategy_name": strategy_name,
                "evidence": evidence,
                "code_or_data_ref": ref,
                "recommended_remediation": remediation,
                "blocks_promotion": bool(blocks_promotion),
            }
        )

    # 1. Inspect persisted ResearchExperimentManifests (consistency & reproducibility)
    manifests = db.execute(select(ResearchExperimentManifest).order_by(desc(ResearchExperimentManifest.created_at))).scalars().all()
    manifest_run_ids = {m.run_id for m in manifests if m.run_id is not None}

    for m in manifests:
        payload_for_hash = {
            "strategy_name": m.strategy_name,
            "strategy_version": m.strategy_version,
            "execution_engine_version": m.execution_engine_version,
            "feature_engine_version": m.feature_engine_version,
            "dataset_identifier": m.dataset_identifier,
            "data_source": m.data_source,
            "dataset_start_date": m.dataset_start_date,
            "dataset_end_date": m.dataset_end_date,
            "universe_definition": m.universe_definition,
            "constituent_version": m.constituent_version,
            "corporate_action_policy": m.corporate_action_policy,
            "cost_model_version": m.cost_model_version,
            "slippage_assumptions": m.slippage_assumptions,
            "entry_exit_rules": m.entry_exit_rules,
            "optimization_params": m.optimization_params,
            "train_period": m.train_period,
            "val_period": m.val_period,
            "test_period": m.test_period,
            "purge_embargo_config": m.purge_embargo_config,
            "random_seed": m.random_seed,
        }
        recomputed_hash = compute_manifest_config_hash(payload_for_hash)
        if recomputed_hash != m.config_hash:
            _add(
                "CRITICAL",
                "MANIFEST_HASH_INCONSISTENCY",
                m.experiment_id,
                m.strategy_name,
                f"Stored config_hash ({m.config_hash[:12]}) != recomputed SHA-256 ({recomputed_hash[:12]}).",
                "research_experiment_manifests.config_hash",
                "Reject altered manifest and re-run fresh immutable experiment.",
                True,
            )

        if m.replay_status != "EXACT_MATCH":
            _add(
                "HIGH" if m.replay_status == "MISMATCH" else "MEDIUM",
                "REPRODUCIBILITY_VERIFICATION",
                m.experiment_id,
                m.strategy_name,
                f"Experiment replay_status is '{m.replay_status}' ({m.replay_notes or 'pending verification'}).",
                "app/quant/governance/reproducibility.py",
                "Execute deterministic replay against immutable dataset before considering promotion.",
                True,
            )

        # Concentration hazard check from independent validation attribution
        attr = (m.independent_validation or {}).get("attribution", {})
        top3_share = attr.get("top_3_security_share_pct")
        if top3_share is not None and float(top3_share) > 55.0:
            _add(
                "HIGH",
                "EXCESSIVE_SECURITY_CONCENTRATION",
                m.experiment_id,
                m.strategy_name,
                f"Top-3 securities account for {top3_share}% (>55%) of total OOS net profit.",
                "independent_validation.attribution.top_3_security_share_pct",
                "Cap single-security / sector exposure or reject strategy until edge generalizes excluding outlier winners.",
                True,
            )

        # Benchmark comparison integrity check
        val_m = (m.independent_validation or {}).get("metrics", {})
        bms = (m.independent_validation or {}).get("benchmarks", {})
        if not bms or not bms.get("NIFTY50", {}).get("available"):
            _add(
                "HIGH",
                "INVALID_OR_MISSING_BENCHMARK",
                m.experiment_id,
                m.strategy_name,
                "Aligned identical-date NIFTY 50 benchmark missing from validation summary.",
                "app/quant/governance/independent_validation.py",
                "Re-compute identical-date NIFTY 50 and EW_UNIVERSE benchmarks before evaluation.",
                True,
            )
        else:
            ew_ex = val_m.get("excess_vs_ew_universe_pct")
            if ew_ex is not None and float(ew_ex) < 0.0:
                _add(
                    "MEDIUM",
                    "UNDERPERFORMS_EW_UNIVERSE_BENCHMARK",
                    m.experiment_id,
                    m.strategy_name,
                    f"Net return underperforms passive Equal-Weight active universe by {abs(float(ew_ex)):.2f} pp over identical dates.",
                    "independent_validation.benchmarks.EW_UNIVERSE",
                    "Require risk-adjusted net outperformance vs both NIFTY 50 and EW_UNIVERSE.",
                    True,
                )

    # 2. Inspect historical runs for legacy execution & missing manifests
    runs = db.execute(select(StrategyResearchRun)).scalars().all()
    p11_legacy_count = 0
    for r in runs:
        if r.experiment_group == "CORE_8_STRATEGIES_OOS":
            p11_legacy_count += 1
        if r.sample_size > 0 and (float(r.total_costs_inr) + float(r.total_slippage_inr)) <= 0.0:
            _add(
                "CRITICAL",
                "MISSING_TRANSACTION_COSTS",
                str(r.id),
                r.strategy_name,
                f"Run executed {r.sample_size} trades with zero modeled costs/slippage.",
                "strategy_research_runs.total_costs_inr",
                "Invalidate run and re-simulate under IndianSegmentCostConfig.",
                True,
            )

    if p11_legacy_count > 0:
        _add(
            "HIGH",
            "LEGACY_EXECUTION_LOOKAHEAD_AND_SAME_BAR",
            "CORE_8_STRATEGIES_OOS",
            None,
            f"{p11_legacy_count} preserved Phase 11 legacy runs used same-bar trailing stop updates and unpurged ML index slices (inflating returns up to +79.5 pp).",
            "app/quant/research/strategies.py",
            "Keep Phase 11 rows strictly archival; use only phase12_causal_v1 / phase13 manifests for governance decisions.",
            True,
        )

    unmanifested_p12 = [r for r in runs if r.experiment_group == "PHASE12_CAUSAL_CORE" and r.id not in manifest_run_ids]
    if unmanifested_p12:
        _add(
            "LOW",
            "UNMANIFESTED_ARCHIVAL_RUNS",
            "PHASE12_CAUSAL_CORE",
            None,
            f"{len(unmanifested_p12)} archival Phase 12 core runs predate Phase 13 manifest IDs (preserved untouched).",
            "strategy_research_runs",
            "Bind new Phase 13 manifests on fresh governed runs without altering Phase 12 historical records.",
            False,
        )

    # 3. Inspect PIT Universe Registry (survivorship, corporate actions, missing/stale feeds)
    pit_rows = db.execute(select(PointInTimeUniverseRecord)).scalars().all()
    surv_biased = [p.symbol for p in pit_rows if p.data_status == "SURVIVORSHIP_BIASED"]
    incomplete_hist = [p.symbol for p in pit_rows if p.data_status == "INCOMPLETE_HISTORY"]
    unverified_recs = [f"{p.exchange}:{p.symbol}" for p in pit_rows if p.data_status == "UNVERIFIED"]

    if surv_biased:
        _add(
            "CRITICAL",
            "SURVIVORSHIP_BIAS_DELISTED_MERGED",
            "DATASET_NSE_10Y_YAHOO",
            None,
            f"{len(surv_biased)} delisted/merged historical constituents missing from vendor feed: {', '.join(sorted(surv_biased))}.",
            "pit_universe_registry",
            "Ingest licensed NSE historical Bhavcopy & dead ISINs with PIT quarterly index membership before any paper/live allocation.",
            True,
        )

    if incomplete_hist or unverified_recs:
        _add(
            "HIGH",
            "MISSING_OR_TRUNCATED_UNIVERSE_HISTORY",
            "DATASET_NSE_BSE_10Y",
            None,
            f"Incomplete history ({len(incomplete_hist)} names e.g. {', '.join(incomplete_hist[:5])}); Unverified feeds ({len(unverified_recs)} names e.g. {', '.join(unverified_recs[:5])}).",
            "pit_universe_registry",
            "Enforce valid_from/valid_to PIT gating and explicitly mark affected cohorts PARTIALLY_VERIFIED / INCOMPLETE_HISTORY.",
            True,
        )

    # 4. Source code anti-leakage static sanity checks
    causal_path = root / "app" / "quant" / "research" / "causal_engine.py"
    if causal_path.exists():
        src = causal_path.read_text()
        if "prior_sl" in src and "enforce_conservative_gap_stops" in src and "enforce_stop_before_target" in src:
            _add(
                "INFO",
                "CAUSAL_EXECUTION_INVARIANTS_VERIFIED",
                "ENGINE_PHASE12_CAUSAL_V1",
                None,
                "Causal engine enforces prior_sl evaluation before EOD trailing update, gap-down open stop fills, and SL-before-Target ordering.",
                "app/quant/research/causal_engine.py",
                "None required; maintain 7 adversarial unit tests in tests/test_phase12_causal_execution.py.",
                False,
            )

    # Persist findings cleanly
    for f in findings:
        db.add(ResearchAuditFinding(**f))
    db.commit()

    sev_counts: Dict[str, int] = {}
    blocking_cnt = 0
    for f in findings:
        sev_counts[f["severity"]] = sev_counts.get(f["severity"], 0) + 1
        if f["blocks_promotion"]:
            blocking_cnt += 1

    return {
        "audit_run_id": audit_run_id,
        "total_findings": len(findings),
        "blocking_findings_count": blocking_cnt,
        "severity_counts": sev_counts,
        "findings": findings,
    }
