"""Phase 13 Module 1: Research Reproducibility Engine, Immutable Manifests & Deterministic Replay."""

from __future__ import annotations

import hashlib
from importlib import metadata as importlib_metadata
import json
import os
import platform
import random
import subprocess
from typing import Any, Dict, List, Optional, Tuple
import uuid

import numpy as np
import pandas as pd

from app.quant.research.causal_engine import CausalExecutionConfig, run_causal_simulation
from app.quant.research.costs import IndianSegmentCostConfig


STRATEGY_VERSION = "phase13_rules_v1"
FEATURE_ENGINE_VERSION = "phase9_51f_causal_v1"
COST_MODEL_VERSION = "indian_segment_v2_stt_stamp_dp"


def collect_runtime_environment() -> Dict[str, Any]:
    """Capture exact Python, ML library versions & git HEAD without fabricating unavailable fields."""
    pkg_names = ["numpy", "pandas", "scikit-learn", "xgboost", "lightgbm", "torch", "sqlalchemy", "fastapi"]
    versions: Dict[str, Optional[str]] = {}
    for p in pkg_names:
        try:
            versions[p] = importlib_metadata.version(p)
        except Exception:
            versions[p] = None

    git_hash: Optional[str] = None
    try:
        git_hash = (
            subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], stderr=subprocess.DEVNULL, timeout=3)
            .decode("utf-8")
            .strip()
        )
    except Exception:
        git_hash = None

    return {
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "packages": versions,
        "git_commit_hash": git_hash,
    }


def compute_manifest_config_hash(payload: Dict[str, Any]) -> str:
    """Compute canonical SHA-256 hash over immutable experiment parameters & environment."""
    hash_keys = {
        k: payload.get(k)
        for k in (
            "strategy_name",
            "strategy_version",
            "execution_engine_version",
            "feature_engine_version",
            "dataset_identifier",
            "data_source",
            "dataset_start_date",
            "dataset_end_date",
            "universe_definition",
            "constituent_version",
            "corporate_action_policy",
            "cost_model_version",
            "slippage_assumptions",
            "entry_exit_rules",
            "optimization_params",
            "train_period",
            "val_period",
            "test_period",
            "purge_embargo_config",
            "random_seed",
        )
    }
    encoded = json.dumps(hash_keys, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_manifest_payload(
    strategy_name: str,
    execution_engine_version: str,
    dataset_identifier: str,
    data_source: str,
    dataset_start_date: str,
    dataset_end_date: str,
    universe_definition: str,
    constituent_version: str,
    corporate_action_policy: str,
    slippage_assumptions: Dict[str, Any],
    entry_exit_rules: Dict[str, Any],
    optimization_params: Dict[str, Any],
    train_period: str,
    val_period: str,
    test_period: str,
    purge_embargo_config: Dict[str, Any],
    integrity_classification: str,
    universe_completeness_score: float,
    random_seed: int = 42,
    strategy_version: str = STRATEGY_VERSION,
    feature_engine_version: str = FEATURE_ENGINE_VERSION,
    cost_model_version: str = COST_MODEL_VERSION,
    experiment_id: Optional[str] = None,
) -> Dict[str, Any]:
    env = collect_runtime_environment()
    exp_id = experiment_id or f"EXP-{strategy_name[:18].upper()}-{uuid.uuid4().hex[:8].upper()}"
    payload: Dict[str, Any] = {
        "experiment_id": exp_id,
        "strategy_name": strategy_name,
        "strategy_version": strategy_version,
        "execution_engine_version": execution_engine_version,
        "feature_engine_version": feature_engine_version,
        "dataset_identifier": dataset_identifier,
        "data_source": data_source,
        "dataset_start_date": dataset_start_date,
        "dataset_end_date": dataset_end_date,
        "universe_definition": universe_definition,
        "constituent_version": constituent_version,
        "corporate_action_policy": corporate_action_policy,
        "cost_model_version": cost_model_version,
        "slippage_assumptions": slippage_assumptions,
        "entry_exit_rules": entry_exit_rules,
        "optimization_params": optimization_params,
        "train_period": train_period,
        "val_period": val_period,
        "test_period": test_period,
        "purge_embargo_config": purge_embargo_config,
        "random_seed": int(random_seed),
        "git_commit_hash": env["git_commit_hash"],
        "runtime_versions": {
            "python": env["python_version"],
            "platform": env["platform"],
            **env["packages"],
        },
        "integrity_classification": integrity_classification,
        "universe_completeness_score": round(float(universe_completeness_score), 4),
    }
    payload["config_hash"] = compute_manifest_config_hash(payload)
    return payload


def _trade_signature(t: Dict[str, Any]) -> Tuple[str, str, str, float, float, int, str]:
    return (
        str(t["symbol"]),
        str(t["entry_date"]),
        str(t["exit_date"]),
        round(float(t["entry_price"]), 2),
        round(float(t["exit_price"]), 2),
        int(t["quantity"]),
        str(t["exit_reason"]),
    )


def replay_experiment_deterministically(
    manifest: Any,
    original_summary: Dict[str, Any],
    original_trades: List[Dict[str, Any]],
    universe_frames: Dict[str, tuple[str, str, str, pd.DataFrame]],
    benchmark_return_pct: float = 0.0,
) -> Dict[str, Any]:
    """Deterministically replay a persisted manifest and verify trade-by-trade & metric identity."""
    eng_ver = getattr(manifest, "execution_engine_version", "") or manifest.get("execution_engine_version", "")
    if not eng_ver.startswith("phase12_causal") and not eng_ver.startswith("phase13_causal"):
        return {
            "replay_status": "NON_REPLAYABLE_LEGACY",
            "trade_ledger_match": False,
            "original_trades_count": len(original_trades),
            "replayed_trades_count": 0,
            "matched_trades": 0,
            "metric_diffs": {},
            "notes": (
                f"Engine version '{eng_ver}' predates immutable Phase 12/13 causal manifests "
                "(lacked pinned gap-down open stop rules, prior-bar trailing invariants, and dev-cutoff seed lock). "
                "Preserved historical record without alteration."
            ),
        }

    test_period = str(getattr(manifest, "test_period", None) or manifest["test_period"])
    if ".." not in test_period:
        return {
            "replay_status": "MISMATCH",
            "trade_ledger_match": False,
            "original_trades_count": len(original_trades),
            "replayed_trades_count": 0,
            "matched_trades": 0,
            "metric_diffs": {},
            "notes": f"Invalid test_period format '{test_period}'; expected YYYY-MM-DD..YYYY-MM-DD.",
        }

    start_s, end_s = [p.strip() for p in test_period.split("..", 1)]
    all_ts = sorted({d for _, _, _, df in universe_frames.values() for d in df["timestamp"].tolist()})
    in_range = [d for d in all_ts if start_s <= pd.Timestamp(d).date().isoformat() <= end_s]
    if len(in_range) < 2:
        return {
            "replay_status": "MISMATCH",
            "trade_ledger_match": False,
            "original_trades_count": len(original_trades),
            "replayed_trades_count": 0,
            "matched_trades": 0,
            "metric_diffs": {},
            "notes": f"Insufficient market candles in workspace DB for replay window {test_period}.",
        }

    seed = int(getattr(manifest, "random_seed", None) or manifest.get("random_seed", 42))
    random.seed(seed)
    np.random.seed(seed)

    opt = dict(getattr(manifest, "optimization_params", None) or manifest["optimization_params"])
    slip = dict(getattr(manifest, "slippage_assumptions", None) or manifest["slippage_assumptions"])
    rules = dict(getattr(manifest, "entry_exit_rules", None) or manifest["entry_exit_rules"])
    strat_name = str(getattr(manifest, "strategy_name", None) or manifest["strategy_name"])

    cost_cfg = IndianSegmentCostConfig.delivery_standard()
    exec_cfg = CausalExecutionConfig(
        slippage_multiplier=float(slip.get("slippage_multiplier", 1.0)),
        spread_multiplier=float(slip.get("spread_multiplier", 1.0)),
        max_participation_rate=float(slip.get("max_participation_rate", 0.05)),
        enforce_next_bar_open=bool(rules.get("enforce_next_bar_open", True)),
        enforce_conservative_gap_stops=bool(rules.get("enforce_conservative_gap_stops", True)),
        enforce_stop_before_target=bool(rules.get("enforce_stop_before_target", True)),
        enforce_prior_bar_trailing=bool(rules.get("enforce_prior_bar_trailing", True)),
        enforce_zero_vol_block=bool(rules.get("enforce_zero_vol_block", True)),
        enforce_holiday_check=bool(rules.get("enforce_holiday_check", True)),
        reject_stale_data=bool(rules.get("reject_stale_data", True)),
        enable_partial_fills=bool(rules.get("enable_partial_fills", True)),
        delay_entry_bars=int(rules.get("delay_entry_bars", 0)),
    )

    rep_summary, rep_trades = run_causal_simulation(
        strategy_name=strat_name,
        universe_frames=universe_frames,
        start_date=in_range[0],
        end_date=in_range[-1],
        holding_days=int(opt.get("holding_days", 15)),
        exit_mode=str(opt.get("exit_mode", "ATR_TRAILING")),
        atr_stop_mult=float(opt.get("atr_stop_mult", 2.8)),
        segment_cfg=cost_cfg,
        exec_cfg=exec_cfg,
        benchmark_return_pct=benchmark_return_pct,
    )

    orig_sigs = [_trade_signature(t) for t in original_trades]
    rep_sigs = [_trade_signature(t) for t in rep_trades]
    matched = sum(1 for a, b in zip(orig_sigs, rep_sigs) if a == b)
    ledger_exact = orig_sigs == rep_sigs

    diffs = {
        "net_return_pct_diff": round(float(rep_summary["net_return_pct"]) - float(original_summary.get("net_return_pct", 0.0)), 6),
        "sharpe_ratio_diff": round(float(rep_summary["sharpe_ratio"]) - float(original_summary.get("sharpe_ratio", 0.0)), 6),
        "sample_size_diff": int(rep_summary["sample_size"]) - int(original_summary.get("sample_size", 0)),
        "total_costs_inr_diff": round(float(rep_summary["total_costs_inr"]) - float(original_summary.get("total_costs_inr", 0.0)), 2),
    }
    metrics_exact = (
        abs(diffs["net_return_pct_diff"]) <= 1e-4
        and abs(diffs["sharpe_ratio_diff"]) <= 1e-4
        and diffs["sample_size_diff"] == 0
    )

    is_exact = ledger_exact and metrics_exact
    return {
        "replay_status": "EXACT_MATCH" if is_exact else "MISMATCH",
        "trade_ledger_match": ledger_exact,
        "original_trades_count": len(orig_sigs),
        "replayed_trades_count": len(rep_sigs),
        "matched_trades": matched,
        "metric_diffs": diffs,
        "config_hash": getattr(manifest, "config_hash", None) or manifest.get("config_hash"),
        "notes": (
            "100% deterministic trade-for-trade and metric match verified under pinned manifest & seed."
            if is_exact
            else f"Replay divergence detected (matched {matched}/{len(orig_sigs)} trades; diffs={diffs})."
        ),
    }
