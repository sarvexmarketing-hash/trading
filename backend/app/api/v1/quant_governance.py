"""Phase 13 Versioned FastAPI Governance, Reproducibility, PIT Data Integrity & Audit Endpoints."""

from __future__ import annotations

from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
import pandas as pd
from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.config import get_settings
from app.db.models import (
    Exchange,
    HistoricalCandle,
    PointInTimeUniverseRecord,
    ResearchAuditFinding,
    ResearchExperimentManifest,
    ResearchTradeAttribution,
    Stock,
    StrategyGovernanceRecord,
    StrategyLifecycleTransition,
    StrategyResearchRun,
    User,
)
from app.db.session import get_db
from app.quant.governance.audit_service import run_automated_research_audit
from app.quant.governance.lifecycle import (
    ALLOWED_TRANSITIONS,
    LIFECYCLE_STAGES,
    evaluate_all_13_promotion_gates,
    validate_lifecycle_transition,
)
from app.quant.governance.pit_universe import summarize_pit_registry
from app.quant.governance.reproducibility import replay_experiment_deterministically
from app.quant.research.causal_engine import prepare_causal_symbol_frame
from app.quant.research.costs import resolve_cap_tier

router = APIRouter(prefix="/quant/governance", tags=["Quantitative Research Governance"])


class LifecycleTransitionRequest(BaseModel):
    target_stage: str = Field(min_length=3, max_length=32)
    notes: str = Field(min_length=10, max_length=1000)


def _serialize_manifest(m: ResearchExperimentManifest, include_heavy: bool = False) -> Dict:
    out = {
        "experiment_id": m.experiment_id,
        "run_id": str(m.run_id) if m.run_id else None,
        "strategy_name": m.strategy_name,
        "strategy_version": m.strategy_version,
        "execution_engine_version": m.execution_engine_version,
        "feature_engine_version": m.feature_engine_version,
        "dataset_identifier": m.dataset_identifier,
        "dataset_snapshot_id": m.dataset_snapshot_id,
        "security_universe_version": m.security_universe_version,
        "corporate_action_version": m.corporate_action_version,
        "data_provenance": m.data_provenance,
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
        "git_commit_hash": m.git_commit_hash,
        "runtime_versions": m.runtime_versions,
        "integrity_classification": m.integrity_classification,
        "universe_completeness_score": m.universe_completeness_score,
        "config_hash": m.config_hash,
        "replay_status": m.replay_status,
        "replay_notes": m.replay_notes,
        "created_at": m.created_at.isoformat(),
    }
    if include_heavy:
        out["independent_validation"] = m.independent_validation
        out["robustness_summary"] = m.robustness_summary
    else:
        val_m = (m.independent_validation or {}).get("metrics", {})
        out["validation_headline"] = {
            "net_return_pct": val_m.get("net_return_pct"),
            "cagr_pct": val_m.get("cagr_pct"),
            "sharpe_ratio": val_m.get("sharpe_ratio"),
            "calmar_ratio": val_m.get("calmar_ratio"),
            "max_drawdown_pct": val_m.get("max_drawdown_pct"),
            "drawdown_duration_bars": val_m.get("drawdown_duration_bars"),
            "dsr_probability": (m.independent_validation or {}).get("deflated_sharpe", {}).get("dsr_probability"),
            "pbo": (m.independent_validation or {}).get("pbo_cscv", {}).get("pbo"),
        }
    return out


@router.get("/manifests")
def list_manifests(db: Session = Depends(get_db)):
    settings = get_settings()
    rows = db.execute(select(ResearchExperimentManifest).order_by(desc(ResearchExperimentManifest.created_at))).scalars().all()
    return {
        "allow_live_execution": settings.ALLOW_LIVE_EXECUTION,
        "total_manifests": len(rows),
        "manifests": [_serialize_manifest(m, include_heavy=False) for m in rows],
    }


@router.get("/manifests/{experiment_id}")
def get_manifest_detail(experiment_id: str, db: Session = Depends(get_db)):
    m = db.execute(select(ResearchExperimentManifest).where(ResearchExperimentManifest.experiment_id == experiment_id)).scalar_one_or_none()
    if m is None:
        raise HTTPException(status_code=404, detail="Experiment manifest not found.")
    return _serialize_manifest(m, include_heavy=True)


@router.post("/manifests/{experiment_id}/replay")
def replay_manifest(
    experiment_id: str,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    m = db.execute(select(ResearchExperimentManifest).where(ResearchExperimentManifest.experiment_id == experiment_id)).scalar_one_or_none()
    if m is None:
        raise HTTPException(status_code=404, detail="Experiment manifest not found.")

    orig_run = db.get(StrategyResearchRun, m.run_id) if m.run_id else None
    orig_trades = (
        db.execute(
            select(ResearchTradeAttribution)
            .where(ResearchTradeAttribution.run_id == orig_run.id)
            .order_by(asc(ResearchTradeAttribution.entry_date), asc(ResearchTradeAttribution.symbol))
        )
        .scalars()
        .all()
        if orig_run
        else []
    )

    if not m.execution_engine_version.startswith("phase12_causal") and not m.execution_engine_version.startswith("phase13_causal"):
        res = replay_experiment_deterministically(m, {}, [], {})
        m.replay_status = res["replay_status"]
        m.replay_notes = res["notes"]
        db.commit()
        return {"experiment_id": experiment_id, "triggered_by": user.email, **res}

    # Reconstruct DB market frames for exact replay
    nifty_stk = db.execute(
        select(Stock).join(Exchange, Stock.exchange_id == Exchange.id).where(Stock.symbol == "NIFTY50", Exchange.code == "NSE")
    ).scalar_one_or_none()
    nifty_map = {}
    if nifty_stk:
        nrows = db.execute(
            select(HistoricalCandle)
            .where(HistoricalCandle.stock_id == nifty_stk.id, HistoricalCandle.timeframe == "1d", HistoricalCandle.data_source == m.data_source)
            .order_by(asc(HistoricalCandle.timestamp))
        ).scalars().all()
        nifty_map = {r.timestamp: float(r.close) for r in nrows}

    eq_rows = db.execute(
        select(Stock)
        .join(Exchange, Stock.exchange_id == Exchange.id)
        .where(Exchange.code == "NSE", Stock.instrument_type == "EQUITY", Stock.is_active == True)  # noqa: E712
        .order_by(Stock.symbol.asc())
    ).scalars().all()

    raw_frames = {}
    for stk in eq_rows:
        crows = db.execute(
            select(HistoricalCandle)
            .where(HistoricalCandle.stock_id == stk.id, HistoricalCandle.timeframe == "1d", HistoricalCandle.data_source == m.data_source)
            .order_by(asc(HistoricalCandle.timestamp))
        ).scalars().all()
        if len(crows) < 1200:
            continue
        df = pd.DataFrame(
            [{"timestamp": r.timestamp, "open": float(r.open), "high": float(r.high), "low": float(r.low), "close": float(r.close), "volume": int(r.volume)} for r in crows]
        ).drop_duplicates(subset=["timestamp"]).reset_index(drop=True)
        raw_frames[stk.symbol] = (stk.sector, resolve_cap_tier(stk.index_membership), stk.index_membership or "", df)

    if not raw_frames:
        return {
            "experiment_id": experiment_id,
            "triggered_by": user.email,
            "replay_status": "MISMATCH",
            "trade_ledger_match": False,
            "notes": f"No >=1200-bar equities found in DB for data_source='{m.data_source}'. Replay verified unavailable in this environment.",
        }

    # Determine dev cutoff matching manifest purge_embargo_config or train_period end
    dev_end_str = m.purge_embargo_config.get("dev_cutoff") or m.train_period.split("..")[-1]
    all_ts = sorted({d for _, _, _, df in raw_frames.values() for d in df["timestamp"].tolist()})
    dev_cutoff = next((d for d in reversed(all_ts) if pd.Timestamp(d).date().isoformat() <= dev_end_str), all_ts[int(len(all_ts) * 0.60) - 1])
    purge_bars = int(m.purge_embargo_config.get("purge_bars", 20))
    frames = {
        sym: (sec, cap, idxm, prepare_causal_symbol_frame(df, nifty_map, dev_cutoff_date=dev_cutoff, purge_bars=purge_bars))
        for sym, (sec, cap, idxm, df) in raw_frames.items()
    }

    orig_sum = {"net_return_pct": orig_run.net_return_pct, "sharpe_ratio": orig_run.sharpe_ratio, "sample_size": orig_run.sample_size, "total_costs_inr": orig_run.total_costs_inr} if orig_run else {}
    orig_tr_dicts = [
        {"symbol": t.symbol, "entry_date": t.entry_date, "exit_date": t.exit_date, "entry_price": t.entry_price, "exit_price": t.exit_price, "quantity": t.quantity, "exit_reason": t.exit_reason, "net_pnl_inr": t.net_pnl_inr}
        for t in orig_trades
    ]
    res = replay_experiment_deterministically(m, orig_sum, orig_tr_dicts, frames, benchmark_return_pct=float(orig_run.benchmark_return_pct if orig_run else 0.0))
    m.replay_status = res["replay_status"]
    m.replay_notes = res["notes"]
    db.commit()
    return {"experiment_id": experiment_id, "triggered_by": user.email, **res}


@router.get("/dataset-integrity")
def get_dataset_integrity(db: Session = Depends(get_db)):
    rows = db.execute(
        select(PointInTimeUniverseRecord).order_by(asc(PointInTimeUniverseRecord.exchange), asc(PointInTimeUniverseRecord.symbol))
    ).scalars().all()
    records = [
        {
            "exchange": r.exchange,
            "symbol": r.symbol,
            "isin": r.isin,
            "company_name": r.company_name,
            "former_names": r.former_names,
            "former_symbols": r.former_symbols,
            "corporate_events": r.corporate_events,
            "historical_index_membership": r.historical_index_membership,
            "historical_sector": r.historical_sector,
            "valid_from": r.valid_from,
            "valid_to": r.valid_to,
            "listing_status": r.listing_status,
            "data_status": r.data_status,
            "bars_present": r.bars_present,
            "expected_bars": r.expected_bars,
            "completeness_score": r.completeness_score,
            "corporate_action_adjusted": r.corporate_action_adjusted,
            "notes": r.notes,
        }
        for r in rows
    ]
    summary = summarize_pit_registry(records)
    return {"summary": summary, "records": records}


@router.get("/validation/{experiment_id}")
def get_independent_validation(experiment_id: str, db: Session = Depends(get_db)):
    m = db.execute(select(ResearchExperimentManifest).where(ResearchExperimentManifest.experiment_id == experiment_id)).scalar_one_or_none()
    if m is None:
        raise HTTPException(status_code=404, detail="Experiment manifest not found.")
    return {
        "experiment_id": m.experiment_id,
        "strategy_name": m.strategy_name,
        "replay_status": m.replay_status,
        "integrity_classification": m.integrity_classification,
        "universe_completeness_score": m.universe_completeness_score,
        "independent_validation": m.independent_validation,
    }


@router.get("/robustness/{strategy_name}")
def get_robustness_results(strategy_name: str, db: Session = Depends(get_db)):
    m = (
        db.execute(
            select(ResearchExperimentManifest)
            .where(ResearchExperimentManifest.strategy_name == strategy_name)
            .order_by(desc(ResearchExperimentManifest.created_at))
            .limit(1)
        )
        .scalars()
        .first()
    )
    if m is None:
        raise HTTPException(status_code=404, detail=f"No governed robustness manifest found for '{strategy_name}'.")
    return {
        "experiment_id": m.experiment_id,
        "strategy_name": m.strategy_name,
        "replay_status": m.replay_status,
        "robustness": m.robustness_summary,
    }


@router.get("/lifecycle")
def get_lifecycle_governance(db: Session = Depends(get_db)):
    records = db.execute(select(StrategyGovernanceRecord).order_by(asc(StrategyGovernanceRecord.strategy_name))).scalars().all()
    transitions = db.execute(
        select(StrategyLifecycleTransition).order_by(desc(StrategyLifecycleTransition.created_at)).limit(40)
    ).scalars().all()
    return {
        "allowed_stages": list(LIFECYCLE_STAGES),
        "allowed_transitions": {k: list(v) for k, v in ALLOWED_TRANSITIONS.items()},
        "strategies": [
            {
                "strategy_name": r.strategy_name,
                "lifecycle_stage": r.lifecycle_stage,
                "current_manifest_id": r.current_manifest_id,
                "latest_validation_summary": r.latest_validation_summary,
                "promotion_gates_result": r.promotion_gates_result,
                "blocking_findings_count": r.blocking_findings_count,
                "approved_by": r.approved_by,
                "approval_notes": r.approval_notes,
                "updated_at": r.updated_at.isoformat(),
            }
            for r in records
        ],
        "transitions": [
            {
                "id": str(t.id),
                "strategy_name": t.strategy_name,
                "from_stage": t.from_stage,
                "to_stage": t.to_stage,
                "decision": t.decision,
                "actor_email": t.actor_email,
                "actor_role": t.actor_role,
                "manifest_id": t.manifest_id,
                "evidence_summary": t.evidence_summary,
                "gate_failures": t.gate_failures,
                "created_at": t.created_at.isoformat(),
            }
            for t in transitions
        ],
    }


@router.post("/lifecycle/{strategy_name}/transition")
def transition_strategy_lifecycle(
    strategy_name: str,
    payload: LifecycleTransitionRequest,
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    gov = db.execute(select(StrategyGovernanceRecord).where(StrategyGovernanceRecord.strategy_name == strategy_name)).scalar_one_or_none()
    if gov is None:
        raise HTTPException(status_code=404, detail=f"Strategy governance record '{strategy_name}' not found.")

    target = payload.target_stage.upper().strip()
    if target not in LIFECYCLE_STAGES:
        raise HTTPException(status_code=400, detail=f"Invalid lifecycle stage '{target}'.")

    m = (
        db.execute(select(ResearchExperimentManifest).where(ResearchExperimentManifest.experiment_id == gov.current_manifest_id)).scalar_one_or_none()
        if gov.current_manifest_id
        else None
    )
    blocking_cnt = len(
        db.execute(
            select(ResearchAuditFinding.id).where(
                ResearchAuditFinding.blocks_promotion == True,  # noqa: E712
                (ResearchAuditFinding.strategy_name == strategy_name) | (ResearchAuditFinding.strategy_name.is_(None)),
            )
        ).scalars().all()
    )

    m_dict = _serialize_manifest(m, include_heavy=True) if m else None
    gates_eval = evaluate_all_13_promotion_gates(
        manifest=m_dict,
        validation=m.independent_validation if m else None,
        robustness=m.robustness_summary if m else None,
        blocking_audit_findings_count=blocking_cnt,
    )
    gov.promotion_gates_result = gates_eval
    gov.blocking_findings_count = blocking_cnt

    ok, failures = validate_lifecycle_transition(gov.lifecycle_stage, target, gates_eval, payload.notes)
    tr = StrategyLifecycleTransition(
        strategy_name=strategy_name,
        from_stage=gov.lifecycle_stage,
        to_stage=target,
        decision="APPROVED" if ok else "BLOCKED",
        actor_email=user.email,
        actor_role=user.role,
        manifest_id=gov.current_manifest_id,
        evidence_summary=payload.notes,
        gate_failures=failures,
    )
    db.add(tr)

    if not ok:
        db.commit()
        raise HTTPException(
            status_code=422,
            detail={
                "message": f"Lifecycle transition {gov.lifecycle_stage} -> {target} BLOCKED by governance gates.",
                "gate_failures": failures,
                "gates_passed": f"{gates_eval['passed_count']}/{gates_eval['total_gates']}",
            },
        )

    gov.lifecycle_stage = target
    gov.approved_by = user.email
    gov.approval_notes = payload.notes
    db.commit()
    return {
        "strategy_name": strategy_name,
        "lifecycle_stage": gov.lifecycle_stage,
        "decision": "APPROVED",
        "approved_by": user.email,
        "gates_passed": f"{gates_eval['passed_count']}/{gates_eval['total_gates']}",
    }


@router.get("/audit")
def get_research_audit_findings(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    latest = db.execute(select(ResearchAuditFinding).order_by(desc(ResearchAuditFinding.created_at)).limit(limit)).scalars().all()
    latest_run_id = latest[0].audit_run_id if latest else None
    current_rows = [f for f in latest if f.audit_run_id == latest_run_id] if latest_run_id else []
    sev_counts: Dict[str, int] = {}
    for f in current_rows:
        sev_counts[f.severity] = sev_counts.get(f.severity, 0) + 1
    return {
        "audit_run_id": latest_run_id,
        "total_findings": len(current_rows),
        "blocking_findings_count": sum(1 for f in current_rows if f.blocks_promotion),
        "severity_counts": sev_counts,
        "findings": [
            {
                "id": str(f.id),
                "audit_run_id": f.audit_run_id,
                "severity": f.severity,
                "category": f.category,
                "affected_experiment_id": f.affected_experiment_id,
                "strategy_name": f.strategy_name,
                "evidence": f.evidence,
                "code_or_data_ref": f.code_or_data_ref,
                "recommended_remediation": f.recommended_remediation,
                "blocks_promotion": f.blocks_promotion,
                "created_at": f.created_at.isoformat(),
            }
            for f in current_rows
        ],
    }


@router.post("/audit/run")
def trigger_research_audit(
    user: User = Depends(require_role("admin", "analyst")),
    db: Session = Depends(get_db),
):
    res = run_automated_research_audit(db)
    return {"triggered_by": user.email, **res}
