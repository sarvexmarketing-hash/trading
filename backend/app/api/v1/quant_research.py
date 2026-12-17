"""Phase 11 Quantitative Strategy Research, Cost Attribution & Trade Analysis Endpoints."""

import json
from pathlib import Path
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import HistoricalConstituent, ResearchTradeAttribution, StrategyResearchRun
from app.db.session import get_db
from app.quant.research.costs import compute_cost_attribution_matrix
from app.quant.research.phase10_audit import run_phase10_attribution_audit

router = APIRouter(prefix="/quant/research", tags=["Quantitative Research"])


def _serialize_run(r: StrategyResearchRun, include_curves: bool = False) -> dict:
    payload = {
        "run_id": str(r.id),
        "experiment_group": r.experiment_group,
        "strategy_name": r.strategy_name,
        "category": r.category,
        "universe_tier": r.universe_tier,
        "segment": r.segment,
        "horizon_days": r.horizon_days,
        "exit_mode": r.exit_mode,
        "period_start": r.period_start,
        "period_end": r.period_end,
        "selection_status": r.selection_status,
        "sample_size": r.sample_size,
        "total_signals": r.total_signals,
        "directional_accuracy_pct": r.directional_accuracy_pct,
        "precision_pct": r.precision_pct,
        "recall_pct": r.recall_pct,
        "gross_return_pct": r.gross_return_pct,
        "net_return_pct": r.net_return_pct,
        "cagr_pct": r.cagr_pct,
        "max_drawdown_pct": r.max_drawdown_pct,
        "sharpe_ratio": r.sharpe_ratio,
        "sortino_ratio": r.sortino_ratio,
        "profit_factor": r.profit_factor,
        "win_rate_pct": r.win_rate_pct,
        "avg_win_pct": r.avg_win_pct,
        "avg_loss_pct": r.avg_loss_pct,
        "expectancy_per_trade_pct": r.expectancy_per_trade_pct,
        "turnover_pct": r.turnover_pct,
        "total_costs_inr": r.total_costs_inr,
        "total_slippage_inr": r.total_slippage_inr,
        "exposure_pct": r.exposure_pct,
        "bootstrap_ci_low_pct": r.bootstrap_ci_low_pct,
        "bootstrap_ci_high_pct": r.bootstrap_ci_high_pct,
        "bootstrap_p_value": r.bootstrap_p_value,
        "benchmark_name": r.benchmark_name,
        "benchmark_return_pct": r.benchmark_return_pct,
        "excess_return_pct": r.excess_return_pct,
        "execution_engine_version": getattr(r, "execution_engine_version", "phase11_legacy_v1"),
        "survivorship_status": getattr(r, "survivorship_status", "SURVIVORSHIP_BIASED_PARTIAL_PIT"),
        "purge_embargo_bars": getattr(r, "purge_embargo_bars", 0),
        "integrity_flags": getattr(r, "integrity_flags", {}),
        "frozen_params": r.frozen_params,
        "notes": r.notes,
        "created_at": r.created_at.isoformat(),
    }
    if include_curves:
        payload.update(
            {
                "regime_breakdown": r.regime_breakdown,
                "sector_breakdown": r.sector_breakdown,
                "fold_stability": r.fold_stability,
                "sensitivity_grid": r.sensitivity_grid,
                "equity_curve": r.equity_curve,
            }
        )
    return payload


@router.get("/summary")
def get_research_summary(db: Session = Depends(get_db)):
    """Return all persisted Phase 11 strategy research runs grouped cleanly."""
    rows = db.execute(
        select(StrategyResearchRun).order_by(desc(StrategyResearchRun.sharpe_ratio), desc(StrategyResearchRun.created_at))
    ).scalars().all()

    core = [_serialize_run(r, include_curves=True) for r in rows if r.experiment_group == "CORE_8_STRATEGIES_OOS"]
    holding = sorted(
        [_serialize_run(r) for r in rows if r.experiment_group == "HOLDING_PERIOD_SWEEP"],
        key=lambda x: (x["strategy_name"], x["horizon_days"]),
    )
    cap_tiers = [_serialize_run(r) for r in rows if r.experiment_group == "CAP_TIER_COHORTS"]

    return {
        "total_persisted_runs": len(rows),
        "core_strategies": core,
        "holding_period_sweep": holding,
        "cap_tier_cohorts": cap_tiers,
    }


@router.get("/runs/{run_id}")
def get_research_run_detail(
    run_id: str,
    limit: int = Query(default=150, ge=1, le=500),
    db: Session = Depends(get_db),
):
    try:
        uid = uuid.UUID(run_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid run_id UUID") from exc

    run = db.get(StrategyResearchRun, uid)
    if run is None:
        raise HTTPException(status_code=404, detail="Strategy research run not found.")

    trades = db.execute(
        select(ResearchTradeAttribution)
        .where(ResearchTradeAttribution.run_id == run.id)
        .order_by(asc(ResearchTradeAttribution.entry_date))
        .limit(limit)
    ).scalars().all()

    out = _serialize_run(run, include_curves=True)
    out["trades"] = [
        {
            "id": str(t.id),
            "symbol": t.symbol,
            "sector": t.sector,
            "cap_tier": t.cap_tier,
            "regime": t.regime,
            "side": t.side,
            "entry_date": t.entry_date,
            "exit_date": t.exit_date,
            "holding_days": t.holding_days,
            "entry_price": t.entry_price,
            "exit_price": t.exit_price,
            "quantity": t.quantity,
            "exit_reason": t.exit_reason,
            "gross_pnl_inr": t.gross_pnl_inr,
            "brokerage_inr": t.brokerage_inr,
            "statutory_charges_inr": t.statutory_charges_inr,
            "slippage_inr": t.slippage_inr,
            "net_pnl_inr": t.net_pnl_inr,
            "net_return_pct": t.net_return_pct,
            "mfe_pct": t.mfe_pct,
            "mae_pct": t.mae_pct,
        }
        for t in trades
    ]
    return out


@router.get("/cost-matrix")
def get_cost_attribution_matrix(
    notional_inr: float = Query(default=150000.0, ge=1000.0, le=50_000_000.0),
    participation_rate: float = Query(default=0.005, ge=0.0001, le=0.25),
):
    return compute_cost_attribution_matrix(notional_inr=notional_inr, participation_rate=participation_rate)


@router.get("/audit-phase10")
def get_phase10_audit(db: Session = Depends(get_db)):
    cache_path = Path("/tmp/phase11_p10_audit.json")
    if cache_path.exists():
        try:
            return json.loads(cache_path.read_text())
        except Exception:
            pass
    return run_phase10_attribution_audit(db)


@router.get("/phase12-integrity")
def get_phase12_integrity_report(db: Session = Depends(get_db)):
    """Return Phase 12 causal execution integrity, survivorship audit, ablations, stress tests & benchmarks."""
    settings = get_settings()
    rows = db.execute(
        select(StrategyResearchRun).order_by(desc(StrategyResearchRun.sharpe_ratio), desc(StrategyResearchRun.created_at))
    ).scalars().all()
    constituents = db.execute(
        select(HistoricalConstituent).order_by(asc(HistoricalConstituent.status), asc(HistoricalConstituent.symbol))
    ).scalars().all()

    p12_core = [_serialize_run(r, include_curves=True) for r in rows if r.experiment_group == "PHASE12_CAUSAL_CORE"]
    p12_ablations = [_serialize_run(r) for r in rows if r.experiment_group == "PHASE12_MOMENTUM_ABLATIONS"]
    p12_stress = [_serialize_run(r) for r in rows if r.experiment_group == "PHASE12_STRESS_TESTS"]
    p11_core = [_serialize_run(r) for r in rows if r.experiment_group == "CORE_8_STRATEGIES_OOS"]

    p12_by_name = {r["strategy_name"]: r for r in p12_core}
    p11_vs_p12 = [
        {
            "strategy_name": r11["strategy_name"],
            "p11_legacy_net_pct": r11["net_return_pct"],
            "p11_legacy_sharpe": r11["sharpe_ratio"],
            "p11_legacy_max_dd_pct": r11["max_drawdown_pct"],
            "p11_legacy_status": r11["selection_status"],
            "p12_causal_net_pct": p12_by_name[r11["strategy_name"]]["net_return_pct"] if r11["strategy_name"] in p12_by_name else None,
            "p12_causal_sharpe": p12_by_name[r11["strategy_name"]]["sharpe_ratio"] if r11["strategy_name"] in p12_by_name else None,
            "p12_causal_max_dd_pct": p12_by_name[r11["strategy_name"]]["max_drawdown_pct"] if r11["strategy_name"] in p12_by_name else None,
            "p12_causal_p_value": p12_by_name[r11["strategy_name"]]["bootstrap_p_value"] if r11["strategy_name"] in p12_by_name else None,
            "p12_causal_status": p12_by_name[r11["strategy_name"]]["selection_status"] if r11["strategy_name"] in p12_by_name else None,
            "delta_net_pct": round(p12_by_name[r11["strategy_name"]]["net_return_pct"] - r11["net_return_pct"], 2)
            if r11["strategy_name"] in p12_by_name
            else None,
        }
        for r11 in p11_core
    ]

    val_cache: dict = {}
    if p12_core:
        v_path = Path("/tmp/phase12_validation_results.json")
        if v_path.exists():
            try:
                val_cache = json.loads(v_path.read_text())
            except Exception:
                val_cache = {}

    surv_summary = {}
    if constituents:
        s_path = Path("/tmp/phase12_survivorship_audit.json")
        if s_path.exists():
            try:
                surv_summary = json.loads(s_path.read_text()).get("summary", {})
            except Exception:
                surv_summary = {}
        if not surv_summary:
            missing_dm = [c.symbol for c in constituents if c.status in ("DELISTED", "MERGED") and not c.vendor_data_available]
            surv_summary = {
                "survivorship_status": "SURVIVORSHIP_BIASED_PARTIAL_PIT" if missing_dm else "POINT_IN_TIME_VERIFIED",
                "probed_events_total": len(constituents),
                "missing_vendor_history_count": len(missing_dm),
                "missing_vendor_symbols": missing_dm,
            }

    bias_warnings = [
        {
            "severity": "HIGH",
            "code": "SURVIVORSHIP_BIASED_PARTIAL_PIT",
            "message": surv_summary.get(
                "audit_note",
                "Yahoo Finance lacks historical OHLCV for major delisted/merged NSE names (DHFL, RELCAPITAL, HDFC, LTI, MINDTREE); active-roster backtests carry survivorship bias.",
            ),
        },
        {
            "severity": "MEDIUM",
            "code": "DELAYED_PUBLIC_FEED",
            "message": "Market feed is yahoo_finance_delayed (EOD/delayed); real-time exchange tick/L2 orderbook data is absent and ALLOW_LIVE_EXECUTION remains false.",
        },
        {
            "severity": "MEDIUM",
            "code": "CONCENTRATION_AND_FOLD_SENSITIVITY",
            "message": "Momentum returns must be evaluated excluding outlier winners (BSE/SUZLON/MCX) and top chronological folds (F1) before paper-trading promotion.",
        },
    ]

    return {
        "execution_engine_version": "phase12_causal_v1",
        "allow_live_execution": settings.ALLOW_LIVE_EXECUTION,
        "execution_assumptions": {
            "entry_timing": "Next trading bar open[t+1] after confirmed EOD[t] signal",
            "gap_down_stop_rule": "Execute at min(open, prior_sl) minus stressed slippage",
            "same_bar_collision_rule": "Conservative stop-loss evaluated strictly BEFORE target / partial booking",
            "trailing_stop_update": "Updated ONLY at EOD[t] using high[t] AFTER open[t]/low[t] checks against prior_sl[t-1]",
            "walk_forward_purging": "25-bar purge/embargo barrier between inner validation and untouched OOS test window",
            "liquidity_constraints": "NSE market calendar checks, zero-volume & >=19.5% circuit-limit blocking, 5% max ADV partial-fill cap",
        },
        "bias_warnings": bias_warnings,
        "survivorship_audit": {
            "summary": surv_summary,
            "constituents": [
                {
                    "id": str(c.id),
                    "symbol": c.symbol,
                    "company_name": c.company_name,
                    "index_name": c.index_name,
                    "sector": c.sector,
                    "status": c.status,
                    "effective_from": c.effective_from,
                    "effective_to": c.effective_to,
                    "alias_or_successor": c.alias_or_successor,
                    "vendor_data_available": c.vendor_data_available,
                    "bars_available": c.bars_available,
                    "notes": c.notes,
                }
                for c in constituents
            ],
        },
        "meta": val_cache.get("meta", {"preserved_phase11_runs": len(p11_core)}),
        "benchmarks": val_cache.get("benchmarks", {}),
        "causal_core_runs": p12_core,
        "p11_vs_p12_comparison": p11_vs_p12,
        "momentum_ablations": p12_ablations,
        "momentum_folds": val_cache.get("momentum_folds", []),
        "momentum_excl_best_fold": val_cache.get("momentum_excl_best_fold", {}),
        "momentum_top_contributors": val_cache.get("momentum_top_contributors", []),
        "stress_tests": p12_stress,
    }
