"""Phase 13 Module 6: Strategy Promotion Governance, Lifecycle State Machine & 13-Gate Enforcement."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple


LIFECYCLE_STAGES = (
    "RESEARCH",
    "VALIDATION_PENDING",
    "RESEARCH_CANDIDATE",
    "PAPER_TRIAL",
    "PAPER_VALIDATED",
    "REJECTED",
    "RETIRED",
)

ALLOWED_TRANSITIONS: Dict[str, Tuple[str, ...]] = {
    "RESEARCH": ("VALIDATION_PENDING", "REJECTED", "RETIRED"),
    "VALIDATION_PENDING": ("RESEARCH_CANDIDATE", "RESEARCH", "REJECTED", "RETIRED"),
    "RESEARCH_CANDIDATE": ("PAPER_TRIAL", "VALIDATION_PENDING", "REJECTED", "RETIRED"),
    "PAPER_TRIAL": ("PAPER_VALIDATED", "RESEARCH_CANDIDATE", "REJECTED", "RETIRED"),
    "PAPER_VALIDATED": ("RETIRED", "REJECTED"),
    "REJECTED": ("RESEARCH", "RETIRED"),
    "RETIRED": ("RESEARCH",),
}


@dataclass(frozen=True)
class PromotionGateConfig:
    require_point_in_time_verified: bool = True
    min_universe_completeness_score: float = 0.90
    require_causal_execution: bool = True
    require_reproducible_replay: bool = True
    min_trades: int = 50
    min_oos_net_return_pct: float = 10.0
    min_sharpe_ratio: float = 0.90
    max_drawdown_pct: float = 18.0
    require_positive_block_ci_low: bool = True
    max_bootstrap_p_value: float = 0.02
    require_beat_nifty50: bool = True
    require_beat_ew_universe: bool = False  # strictly tracked if available; warning otherwise
    min_positive_folds_ratio: float = 0.75
    max_top3_concentration_share_pct: float = 55.0
    min_3x_slippage_net_return_pct: float = 5.0
    max_param_sharpe_std: float = 0.35


def evaluate_all_13_promotion_gates(
    manifest: Optional[Dict[str, Any]],
    validation: Optional[Dict[str, Any]],
    robustness: Optional[Dict[str, Any]],
    blocking_audit_findings_count: int = 0,
    cfg: Optional[PromotionGateConfig] = None,
) -> Dict[str, Any]:
    """Evaluate all 13 mandatory governance promotion gates. Unavailable inputs ALWAYS fail safely."""
    gcfg = cfg or PromotionGateConfig()
    gates: List[Dict[str, Any]] = []

    def _gate(name: str, passed: bool, actual: Any, threshold: Any, reason: str) -> None:
        gates.append(
            {
                "gate": name,
                "passed": bool(passed),
                "actual": actual,
                "threshold": threshold,
                "reason": reason,
            }
        )

    if not manifest or not validation or not robustness:
        _gate("governance_evidence_completeness", False, "MISSING", "manifest+validation+robustness", "Required governance artifacts missing; promotion blocked.")
        return {
            "eligible_for_promotion": False,
            "passed_count": 0,
            "total_gates": len(gates),
            "failed_gates": [g["gate"] for g in gates if not g["passed"]],
            "gates": gates,
            "config": asdict(gcfg),
        }

    m = validation.get("metrics", {})
    attr = validation.get("attribution", {})
    blk_ci = validation.get("block_bootstrap_trades", {})
    folds = robustness.get("C_parameter_sensitivity", {}).get("fold_stability", [])
    stress = robustness.get("B_execution_stress", [])
    conc = robustness.get("A_concentration", {})
    param_std = robustness.get("C_parameter_sensitivity", {}).get("sharpe_std")

    # Gate 1: Data integrity (no blocking findings + integrity != SURVIVORSHIP_BIASED/UNVERIFIED)
    integ_cls = str(manifest.get("integrity_classification", "UNVERIFIED"))
    _gate(
        "1_data_integrity",
        blocking_audit_findings_count == 0 and integ_cls in ("POINT_IN_TIME_VERIFIED", "PARTIALLY_VERIFIED"),
        f"{integ_cls} (blocking_findings={blocking_audit_findings_count})",
        "POINT_IN_TIME_VERIFIED & 0 blocking findings",
        "Dataset integrity or unresolved blocking audit findings preclude promotion." if (blocking_audit_findings_count > 0 or integ_cls not in ("POINT_IN_TIME_VERIFIED", "PARTIALLY_VERIFIED")) else "Clean data integrity.",
    )

    # Gate 2: Point-in-time universe completeness
    comp_score = float(manifest.get("universe_completeness_score", 0.0))
    pit_ok = (integ_cls == "POINT_IN_TIME_VERIFIED" if gcfg.require_point_in_time_verified else True) and comp_score >= gcfg.min_universe_completeness_score
    _gate(
        "2_pit_universe_completeness",
        pit_ok,
        f"score={comp_score}, class={integ_cls}",
        f"POINT_IN_TIME_VERIFIED & score>={gcfg.min_universe_completeness_score}",
        "Public feed misses delisted/merged historical constituents." if not pit_ok else "PIT universe verified.",
    )

    # Gate 3: Causal execution engine
    eng_ver = str(manifest.get("execution_engine_version", ""))
    causal_ok = eng_ver.startswith("phase12_causal") or eng_ver.startswith("phase13_causal")
    _gate(
        "3_causal_execution",
        causal_ok,
        eng_ver,
        "phase12_causal_v1 / phase13_causal_v1",
        "Strictly causal open[t+1] & gap-down stop rules verified." if causal_ok else "Legacy non-causal engine disallowed.",
    )

    # Gate 4: Minimum trade count
    tr_cnt = int(validation.get("sample_sufficiency", {}).get("trades", 0))
    _gate(
        "4_minimum_trade_count",
        tr_cnt >= gcfg.min_trades,
        tr_cnt,
        f">={gcfg.min_trades}",
        "Adequate trade sample." if tr_cnt >= gcfg.min_trades else f"Sample size {tr_cnt} < {gcfg.min_trades}.",
    )

    # Gate 5: Out-of-sample performance
    net_ret = float(m.get("net_return_pct", 0.0))
    sharpe = float(m.get("sharpe_ratio", 0.0))
    oos_ok = net_ret >= gcfg.min_oos_net_return_pct and sharpe >= gcfg.min_sharpe_ratio
    _gate(
        "5_oos_performance",
        oos_ok,
        f"net={net_ret}%, sharpe={sharpe}",
        f"net>={gcfg.min_oos_net_return_pct}%, sharpe>={gcfg.min_sharpe_ratio}",
        "Meets minimum risk-adjusted OOS threshold." if oos_ok else "Insufficient OOS net return or Sharpe ratio.",
    )

    # Gate 6: Block Bootstrap Confidence Interval (unavailable fails!)
    ci_avail = bool(blk_ci.get("available"))
    ci_low = blk_ci.get("ci_low_pct")
    p_val = blk_ci.get("p_value")
    ci_ok = ci_avail and (ci_low is not None and float(ci_low) > 0.0) and (p_val is not None and float(p_val) <= gcfg.max_bootstrap_p_value)
    _gate(
        "6_confidence_intervals",
        ci_ok,
        f"block_CI=[{ci_low}, {blk_ci.get('ci_high_pct')}], p={p_val}" if ci_avail else "UNAVAILABLE",
        f"CI_low > 0 & p <= {gcfg.max_bootstrap_p_value}",
        "Block bootstrap lower bound strictly positive." if ci_ok else "Block bootstrap CI spans zero, p-value fails, or unavailable.",
    )

    # Gate 7: Benchmark-relative performance (NIFTY 50 & Equal-Weight check)
    ex_n50 = m.get("excess_vs_nifty50_pct")
    bm_ok = ex_n50 is not None and float(ex_n50) > 0.0
    _gate(
        "7_benchmark_relative",
        bm_ok,
        f"excess_vs_NIFTY50={ex_n50}%, excess_vs_EW={m.get('excess_vs_ew_universe_pct')}%",
        "excess_vs_NIFTY50 > 0%",
        "Outperforms NIFTY 50 over identical dates." if bm_ok else "Fails benchmark comparison or benchmark unavailable.",
    )

    # Gate 8: Drawdown
    max_dd = float(m.get("max_drawdown_pct", 99.0))
    dd_ok = max_dd <= gcfg.max_drawdown_pct
    _gate(
        "8_max_drawdown",
        dd_ok,
        f"{max_dd}%",
        f"<={gcfg.max_drawdown_pct}%",
        "Drawdown within institutional ceiling." if dd_ok else f"Max drawdown {max_dd}% exceeds {gcfg.max_drawdown_pct}% limit.",
    )

    # Gate 9: Fold consistency
    n_folds = len(folds)
    pos_folds = sum(1 for f in folds if float(f.get("net_pnl_inr", 0.0)) > 0)
    fold_ok = n_folds >= 3 and (pos_folds / n_folds) >= gcfg.min_positive_folds_ratio
    _gate(
        "9_fold_consistency",
        fold_ok,
        f"{pos_folds}/{n_folds} positive",
        f">={int(gcfg.min_positive_folds_ratio*100)}% folds positive",
        "Consistent across chronological folds." if fold_ok else f"Only {pos_folds}/{n_folds} folds profitable.",
    )

    # Gate 10: Concentration (excl Top-3 + top3 share)
    top3_share = float(attr.get("top_3_security_share_pct", 100.0))
    ex_top3 = next((c for c in conc.get("scenarios", []) if c["scenario"].startswith("excl_top3_")), None)
    ex_top3_ok = ex_top3 is not None and float(ex_top3.get("net_return_pct", 0.0)) > 15.0 and float(ex_top3.get("p_value", 1.0)) <= 0.05
    conc_ok = top3_share <= gcfg.max_top3_concentration_share_pct and ex_top3_ok
    _gate(
        "10_concentration",
        conc_ok,
        f"top3_share={top3_share}%, excl_top3={ex_top3.get('net_return_pct') if ex_top3 else 'N/A'}%",
        f"top3_share<={gcfg.max_top3_concentration_share_pct}% & excl_top3>15% (p<=0.05)",
        "Diversified return attribution." if conc_ok else "Returns excessively concentrated in <=3 outlier symbols.",
    )

    # Gate 11: Cost sensitivity (3.0x slippage survival)
    s3x = next((s for s in stress if s["scenario"] == "slip_3_0x"), None)
    cost_ok = s3x is not None and float(s3x.get("net_return_pct", -99.0)) >= gcfg.min_3x_slippage_net_return_pct
    _gate(
        "11_cost_sensitivity",
        cost_ok,
        f"slip_3x_net={s3x.get('net_return_pct') if s3x else 'UNAVAILABLE'}%",
        f">={gcfg.min_3x_slippage_net_return_pct}% @ 3x slip",
        "Survives 3x slippage stress." if cost_ok else "Cost stress breaks edge or missing stress run.",
    )

    # Gate 12: Parameter stability
    pstd_ok = param_std is not None and float(param_std) <= gcfg.max_param_sharpe_std
    _gate(
        "12_parameter_stability",
        pstd_ok,
        f"sharpe_std={param_std}" if param_std is not None else "UNAVAILABLE",
        f"<={gcfg.max_param_sharpe_std}",
        "Stable across parameter neighbors." if pstd_ok else "High parameter variance or unavailable grid.",
    )

    # Gate 13: Reproducibility
    rep_status = str(manifest.get("replay_status", "PENDING"))
    rep_ok = rep_status == "EXACT_MATCH"
    _gate(
        "13_reproducibility",
        rep_ok,
        rep_status,
        "EXACT_MATCH",
        "Bit-identical deterministic trade & metric replay verified." if rep_ok else f"Replay status '{rep_status}' != EXACT_MATCH.",
    )

    failed = [g["gate"] for g in gates if not g["passed"]]
    return {
        "eligible_for_promotion": len(failed) == 0,
        "passed_count": len(gates) - len(failed),
        "total_gates": len(gates),
        "failed_gates": failed,
        "gates": gates,
        "config": asdict(gcfg),
    }


def validate_lifecycle_transition(
    current_stage: str,
    target_stage: str,
    gates_eval: Dict[str, Any],
    notes: str,
) -> Tuple[bool, List[str]]:
    """Enforce allowed transitions and require all promotion gates for forward research/paper advancement."""
    if current_stage not in ALLOWED_TRANSITIONS:
        return False, [f"Invalid current stage '{current_stage}'."]
    if target_stage not in ALLOWED_TRANSITIONS[current_stage]:
        return False, [f"Transition {current_stage} -> {target_stage} is not permitted by lifecycle state machine."]
    if not notes or len(notes.strip()) < 10:
        return False, ["Explicit documented justification (>= 10 characters) is required for every lifecycle transition."]

    # Demotions / rejections / retirements are always allowed when documented
    if target_stage in ("REJECTED", "RETIRED", "RESEARCH"):
        return True, []

    # Validation check: allow moving RESEARCH -> VALIDATION_PENDING to enqueue review,
    # but advancing into RESEARCH_CANDIDATE, PAPER_TRIAL, or PAPER_VALIDATED requires ALL 13 gates!
    if target_stage in ("RESEARCH_CANDIDATE", "PAPER_TRIAL", "PAPER_VALIDATED"):
        if not gates_eval.get("eligible_for_promotion"):
            return False, list(gates_eval.get("failed_gates", ["UNKNOWN_GATE_FAILURE"]))

    return True, []
