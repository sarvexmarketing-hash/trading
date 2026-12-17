"""Phase 13 Master Research Governance, Reproducibility, Independent Validation & Audit Runner.

Strictly preserves all 37 Phase 11 runs and all 42 Phase 12 runs untouched!
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import sys
from typing import Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app  # noqa: E402, F401 - macOS arm64 OpenMP safe import order
import numpy as np
import pandas as pd
import yfinance as yf
from sqlalchemy import asc, delete, func, select

from app.db.models import (
    Exchange,
    HistoricalCandle,
    ResearchAuditFinding,
    ResearchExperimentManifest,
    ResearchTradeAttribution,
    Stock,
    StrategyGovernanceRecord,
    StrategyLifecycleTransition,
    StrategyResearchRun,
)
from app.db.session import SessionLocal
from app.quant.governance.audit_service import run_automated_research_audit
from app.quant.governance.independent_validation import compute_benchmark_curve_metrics, evaluate_trades_independently
from app.quant.governance.lifecycle import evaluate_all_13_promotion_gates
from app.quant.governance.pit_universe import sync_and_score_pit_universe
from app.quant.governance.reproducibility import build_manifest_payload, replay_experiment_deterministically
from app.quant.governance.robustness_lab import run_strategy_robustness_suite
from app.quant.research.causal_engine import (
    CausalExecutionConfig,
    prepare_causal_symbol_frame,
    run_causal_simulation,
    run_purged_nested_wf,
)
from app.quant.research.costs import IndianSegmentCostConfig, resolve_cap_tier
from app.quant.research.strategies import STRATEGY_SPECS


def probe_nifty500_benchmark() -> pd.DataFrame:
    """Check if Yahoo provides NIFTY 500 (^CRSLDX) historical bars cleanly without fabricating."""
    try:
        df = yf.Ticker("^CRSLDX").history(period="10y", interval="1d", auto_adjust=False)
        if df is None or df.empty:
            return pd.DataFrame()
        df = df.reset_index()
        ts_col = "Date" if "Date" in df.columns else df.columns[0]
        out = pd.DataFrame({"timestamp": pd.to_datetime(df[ts_col]), "close": df["Close"].astype(float)})
        return out.dropna().reset_index(drop=True)
    except Exception:
        return pd.DataFrame()


def load_governed_universe(db, min_bars: int = 1200):
    idx_rows = db.execute(
        select(Stock).join(Exchange, Stock.exchange_id == Exchange.id).where(Exchange.code == "NSE", Stock.instrument_type == "INDEX")
    ).scalars().all()
    index_frames: Dict[str, pd.DataFrame] = {}
    for stk in idx_rows:
        nrows = db.execute(
            select(HistoricalCandle)
            .where(HistoricalCandle.stock_id == stk.id, HistoricalCandle.timeframe == "1d", HistoricalCandle.data_source == "yahoo_finance_delayed")
            .order_by(asc(HistoricalCandle.timestamp))
        ).scalars().all()
        if nrows:
            index_frames[stk.symbol] = pd.DataFrame(
                [{"timestamp": r.timestamp, "close": float(r.close)} for r in nrows]
            ).drop_duplicates("timestamp").reset_index(drop=True)

    nifty_df = index_frames.get("NIFTY50", pd.DataFrame())
    nifty_close_map = dict(zip(nifty_df["timestamp"], nifty_df["close"])) if not nifty_df.empty else {}

    eq_rows = db.execute(
        select(Stock)
        .join(Exchange, Stock.exchange_id == Exchange.id)
        .where(Exchange.code == "NSE", Stock.instrument_type == "EQUITY", Stock.is_active == True)  # noqa: E712
        .order_by(Stock.symbol.asc())
    ).scalars().all()

    raw_frames: Dict[str, tuple[str, str, str, pd.DataFrame]] = {}
    for stk in eq_rows:
        rows = db.execute(
            select(HistoricalCandle)
            .where(HistoricalCandle.stock_id == stk.id, HistoricalCandle.timeframe == "1d", HistoricalCandle.data_source == "yahoo_finance_delayed")
            .order_by(asc(HistoricalCandle.timestamp))
        ).scalars().all()
        if len(rows) < min_bars:
            continue
        df = pd.DataFrame(
            [{"timestamp": r.timestamp, "open": float(r.open), "high": float(r.high), "low": float(r.low), "close": float(r.close), "volume": int(r.volume)} for r in rows]
        ).drop_duplicates(subset=["timestamp"]).reset_index(drop=True)
        raw_frames[stk.symbol] = (stk.sector, resolve_cap_tier(stk.index_membership), stk.index_membership or "", df)

    all_dates = sorted({d for _, _, _, df in raw_frames.values() for d in df["timestamp"].tolist()})
    oos_split_idx = int(len(all_dates) * 0.60)
    inner_val_start = all_dates[int(len(all_dates) * 0.35)]
    dev_cutoff = all_dates[oos_split_idx - 1]
    inner_val_end = all_dates[oos_split_idx - 25]
    oos_start = all_dates[oos_split_idx]
    oos_end = all_dates[-1]

    causal_frames = {
        sym: (sec, cap, idxm, prepare_causal_symbol_frame(df, nifty_close_map, dev_cutoff_date=dev_cutoff, purge_bars=20))
        for sym, (sec, cap, idxm, df) in raw_frames.items()
    }
    return causal_frames, index_frames, all_dates, oos_split_idx, inner_val_start, inner_val_end, dev_cutoff, oos_start, oos_end


def main() -> None:
    db = SessionLocal()
    try:
        # Preserve ALL Phase 11 (37) and Phase 12 (42) StrategyResearchRun rows untouched!
        p13_run_ids = select(StrategyResearchRun.id).where(StrategyResearchRun.experiment_group.like("PHASE13_%"))
        db.execute(delete(ResearchTradeAttribution).where(ResearchTradeAttribution.run_id.in_(p13_run_ids)))
        db.execute(delete(ResearchExperimentManifest))
        db.execute(delete(StrategyResearchRun).where(StrategyResearchRun.experiment_group.like("PHASE13_%")))
        db.execute(delete(StrategyGovernanceRecord))
        db.execute(delete(StrategyLifecycleTransition))
        db.execute(delete(ResearchAuditFinding))
        db.commit()

        p11_cnt = db.execute(select(func.count(StrategyResearchRun.id)).where(StrategyResearchRun.experiment_group.in_(("CORE_8_STRATEGIES_OOS", "HOLDING_PERIOD_SWEEP", "CAP_TIER_COHORTS")))).scalar()
        p12_cnt = db.execute(select(func.count(StrategyResearchRun.id)).where(StrategyResearchRun.experiment_group.like("PHASE12_%"))).scalar()
        print(f"Preserved legacy runs -> Phase 11: {p11_cnt}, Phase 12: {p12_cnt}")

        print("1. Synchronizing Point-in-Time NSE/BSE Universe Registry...")
        pit_summary = sync_and_score_pit_universe(db, expected_window_bars=2467)
        print(f"   PIT Class: {pit_summary['dataset_integrity_classification']} | Completeness: {pit_summary['universe_completeness_score']} | Statuses: {pit_summary['status_counts']}")

        print("2. Loading NSE universe & aligned benchmarks...")
        frames, index_frames, all_dates, oos_split_idx, inner_val_start, inner_val_end, dev_cutoff, oos_start, oos_end = load_governed_universe(db)
        oos_start_s = pd.Timestamp(oos_start).date().isoformat()
        oos_end_s = pd.Timestamp(oos_end).date().isoformat()
        ds_start_s = pd.Timestamp(all_dates[0]).date().isoformat()
        ds_end_s = pd.Timestamp(all_dates[-1]).date().isoformat()
        train_p = f"{ds_start_s}..{pd.Timestamp(dev_cutoff).date().isoformat()}"
        val_p = f"{pd.Timestamp(inner_val_start).date().isoformat()}..{pd.Timestamp(inner_val_end).date().isoformat()}"
        test_p = f"{oos_start_s}..{oos_end_s}"

        nifty500_df = probe_nifty500_benchmark()
        if not nifty500_df.empty:
            index_frames["NIFTY500"] = nifty500_df

        oos_dates = all_dates[oos_split_idx:]
        close_panel = pd.DataFrame({sym: df.set_index("timestamp")["close"] for sym, (_, _, _, df) in frames.items()}).sort_index()
        oos_rets_panel = close_panel.pct_change().loc[oos_dates[0]:oos_dates[-1]]
        ew_daily = oos_rets_panel.mean(axis=1, skipna=True).fillna(0.0)
        ew_eq = (1.0 + ew_daily).cumprod() * 1_000_000.0
        ew_df = pd.DataFrame({"timestamp": ew_eq.index, "close": ew_eq.values})

        cash_df = pd.DataFrame({"timestamp": oos_dates, "close": np.full(len(oos_dates), 1_000_000.0)})

        aligned_benchmarks: Dict[str, Dict] = {}
        for bm_name in ["NIFTY50", "NIFTY500", "NIFTYNEXT50", "NIFTYMIDCAP100", "NIFTYBANK", "NIFTYIT", "NIFTYPHARMA", "NIFTYAUTO", "NIFTYFMCG", "NIFTYMETAL"]:
            aligned_benchmarks[bm_name] = compute_benchmark_curve_metrics(bm_name, index_frames.get(bm_name), oos_start_s, oos_end_s)
        aligned_benchmarks["EW_UNIVERSE"] = compute_benchmark_curve_metrics("EW_UNIVERSE", ew_df, oos_start_s, oos_end_s)
        aligned_benchmarks["CASH_ZERO_RETURN"] = compute_benchmark_curve_metrics("CASH_ZERO_RETURN", cash_df, oos_start_s, oos_end_s)

        nifty_ret = float(aligned_benchmarks["NIFTY50"].get("net_return_pct") or 0.0)
        print(f"   NIFTY50={nifty_ret}% | NIFTY500={aligned_benchmarks['NIFTY500'].get('net_return_pct', 'UNAVAILABLE')} | EW_UNIVERSE={aligned_benchmarks['EW_UNIVERSE']['net_return_pct']}%")

        cost_cfg = IndianSegmentCostConfig.delivery_standard()
        base_exec = CausalExecutionConfig()

        # Re-use Phase 12 causal core frozen parameters where already discovered (avoids re-searching on test set)
        p12_runs = {
            r.strategy_name: r
            for r in db.execute(select(StrategyResearchRun).where(StrategyResearchRun.experiment_group == "PHASE12_CAUSAL_CORE")).scalars().all()
        }

        core_strategies = [
            "momentum_continuation",
            "sector_relative_strength",
            "multi_timeframe_confirmation",
            "trend_following",
            "vol_contraction_expansion",
            "longer_horizon_swing",
            "breakout_confirmation",
            "mean_reversion",
        ]

        governed_summaries = []
        print("3. Executing Governed Experiments + Deterministic Replay + CSCV/DSR + Robustness Lab...")
        for s_name in core_strategies:
            p12_ref = p12_runs.get(s_name)
            if p12_ref and p12_ref.frozen_params:
                frozen = dict(p12_ref.frozen_params)
            else:
                wf_sum, _ = run_purged_nested_wf(s_name, frames, all_dates, cost_cfg, base_exec, nifty_ret, purge_embargo_bars=25)
                frozen = dict(wf_sum["frozen_params"])

            spec = STRATEGY_SPECS[s_name]
            oos_summary, oos_trades = run_causal_simulation(
                strategy_name=s_name,
                universe_frames=frames,
                start_date=oos_start,
                end_date=oos_end,
                holding_days=int(frozen["holding_days"]),
                exit_mode=str(frozen["exit_mode"]),
                atr_stop_mult=float(frozen["atr_stop_mult"]),
                segment_cfg=cost_cfg,
                exec_cfg=base_exec,
                benchmark_return_pct=nifty_ret,
            )

            # Persist clean Phase 13 StrategyResearchRun
            run_row = StrategyResearchRun(
                experiment_group="PHASE13_GOVERNED_CORE",
                strategy_name=s_name,
                category=spec.category,
                universe_tier="ALL_NSE_43",
                segment="DELIVERY",
                horizon_days=int(oos_summary["horizon_days"]),
                exit_mode=str(oos_summary["exit_mode"]),
                period_start=str(oos_summary["period_start"]),
                period_end=str(oos_summary["period_end"]),
                selection_status=str(oos_summary["selection_status"]),
                sample_size=int(oos_summary["sample_size"]),
                total_signals=int(oos_summary["total_signals"]),
                directional_accuracy_pct=float(oos_summary["directional_accuracy_pct"]),
                precision_pct=float(oos_summary["precision_pct"]),
                recall_pct=float(oos_summary["recall_pct"]),
                gross_return_pct=float(oos_summary["gross_return_pct"]),
                net_return_pct=float(oos_summary["net_return_pct"]),
                cagr_pct=float(oos_summary["cagr_pct"]),
                max_drawdown_pct=float(oos_summary["max_drawdown_pct"]),
                sharpe_ratio=float(oos_summary["sharpe_ratio"]),
                sortino_ratio=float(oos_summary["sortino_ratio"]),
                profit_factor=float(oos_summary["profit_factor"]),
                win_rate_pct=float(oos_summary["win_rate_pct"]),
                avg_win_pct=float(oos_summary["avg_win_pct"]),
                avg_loss_pct=float(oos_summary["avg_loss_pct"]),
                expectancy_per_trade_pct=float(oos_summary["expectancy_per_trade_pct"]),
                turnover_pct=float(oos_summary["turnover_pct"]),
                total_costs_inr=float(oos_summary["total_costs_inr"]),
                total_slippage_inr=float(oos_summary["total_slippage_inr"]),
                exposure_pct=float(oos_summary["exposure_pct"]),
                bootstrap_ci_low_pct=float(oos_summary["bootstrap_ci_low_pct"]),
                bootstrap_ci_high_pct=float(oos_summary["bootstrap_ci_high_pct"]),
                bootstrap_p_value=float(oos_summary["bootstrap_p_value"]),
                benchmark_name="NIFTY50_PASSIVE",
                benchmark_return_pct=float(nifty_ret),
                excess_return_pct=float(oos_summary["excess_return_pct"]),
                frozen_params=frozen,
                regime_breakdown=oos_summary["regime_breakdown"],
                sector_breakdown=oos_summary["sector_breakdown"],
                fold_stability=oos_summary["fold_stability"],
                sensitivity_grid=[],
                equity_curve=oos_summary["equity_curve"],
                execution_engine_version="phase13_causal_v1",
                survivorship_status=pit_summary["dataset_integrity_classification"],
                purge_embargo_bars=25,
                integrity_flags={"governed": True, "diagnostics": oos_summary["diagnostics"]},
                notes=oos_summary["selection_reason"],
            )
            db.add(run_row)
            db.flush()
            for t in oos_trades:
                db.add(ResearchTradeAttribution(run_id=run_row.id, **{k: t[k] for k in ("symbol", "sector", "cap_tier", "regime", "side", "entry_date", "exit_date", "holding_days", "entry_price", "exit_price", "quantity", "exit_reason", "gross_pnl_inr", "brokerage_inr", "statutory_charges_inr", "slippage_inr", "net_pnl_inr", "net_return_pct", "mfe_pct", "mae_pct")}))

            # Collect multi-trial neighbor matrix for genuine CSCV PBO + Deflated Sharpe Variance
            grid_sharpes: List[float] = []
            trial_ret_cols: List[np.ndarray] = []
            for h_g in ([10, 15, 20] if spec.default_holding_days >= 10 else [5, 10]):
                for s_g in (2.2, 2.8, 3.2):
                    g_sum, _ = run_causal_simulation(
                        strategy_name=s_name,
                        universe_frames=frames,
                        start_date=oos_start,
                        end_date=oos_end,
                        holding_days=h_g,
                        exit_mode=str(frozen["exit_mode"]),
                        atr_stop_mult=s_g,
                        segment_cfg=cost_cfg,
                        exec_cfg=base_exec,
                        benchmark_return_pct=nifty_ret,
                    )
                    grid_sharpes.append(float(g_sum["sharpe_ratio"]))
                    feq = np.asarray([float(x["equity"]) for x in g_sum["full_equity_curve"]], dtype=float)
                    if len(feq) > 10:
                        trial_ret_cols.append(np.diff(feq) / np.where(feq[:-1] > 0, feq[:-1], 1.0))

            min_len = min((len(c) for c in trial_ret_cols), default=0)
            trial_mat = np.column_stack([c[:min_len] for c in trial_ret_cols]) if min_len >= 80 and len(trial_ret_cols) >= 4 else None

            indep_val = evaluate_trades_independently(
                strategy_name=s_name,
                trades=oos_trades,
                equity_curve=oos_summary["full_equity_curve"],
                aligned_benchmarks=aligned_benchmarks,
                initial_capital=1_000_000.0,
                n_trials_tested=27,
                trial_sharpes=grid_sharpes,
                trial_returns_matrix=trial_mat,
                seed=42,
            )

            robustness = run_strategy_robustness_suite(
                strategy_name=s_name,
                frozen_params=frozen,
                universe_frames=frames,
                oos_start=oos_start,
                oos_end=oos_end,
                nifty_return_pct=nifty_ret,
            )

            manifest_dict = build_manifest_payload(
                strategy_name=s_name,
                execution_engine_version="phase13_causal_v1",
                dataset_identifier="NSE_43_YAHOO_1D_2016_2026",
                data_source="yahoo_finance_delayed",
                dataset_start_date=ds_start_s,
                dataset_end_date=ds_end_s,
                universe_definition="43 Active NSE Large/Mid/Small Equities (>=1200 1d bars)",
                constituent_version="pit_registry_v1_2026_12_15",
                corporate_action_policy="yahoo_split_dividend_adjusted_no_delisted_fill",
                slippage_assumptions={"slippage_multiplier": 1.0, "spread_multiplier": 1.0, "max_participation_rate": 0.05},
                entry_exit_rules={
                    "enforce_next_bar_open": True,
                    "enforce_conservative_gap_stops": True,
                    "enforce_stop_before_target": True,
                    "enforce_prior_bar_trailing": True,
                    "enforce_zero_vol_block": True,
                    "enforce_holiday_check": True,
                    "reject_stale_data": True,
                    "enable_partial_fills": True,
                    "delay_entry_bars": 0,
                },
                optimization_params=frozen,
                train_period=train_p,
                val_period=val_p,
                test_period=test_p,
                purge_embargo_config={"purge_bars": 20, "embargo_bars": 25, "dev_cutoff": pd.Timestamp(dev_cutoff).date().isoformat()},
                integrity_classification=pit_summary["dataset_integrity_classification"],
                universe_completeness_score=pit_summary["universe_completeness_score"],
                random_seed=42,
            )

            replay_res = replay_experiment_deterministically(
                manifest_dict, oos_summary, oos_trades, frames, benchmark_return_pct=nifty_ret
            )

            manifest_row = ResearchExperimentManifest(
                run_id=run_row.id,
                **manifest_dict,
                replay_status=replay_res["replay_status"],
                replay_notes=replay_res["notes"],
                independent_validation=indep_val,
                robustness_summary=robustness,
            )
            db.add(manifest_row)
            governed_summaries.append(
                {
                    "experiment_id": manifest_dict["experiment_id"],
                    "strategy_name": s_name,
                    "replay_status": replay_res["replay_status"],
                    "config_hash": manifest_dict["config_hash"][:16],
                    "metrics": indep_val["metrics"],
                    "block_bootstrap_trades": indep_val["block_bootstrap_trades"],
                    "deflated_sharpe": indep_val["deflated_sharpe"],
                    "pbo_cscv": indep_val["pbo_cscv"],
                    "top3_share_pct": indep_val["attribution"]["top_3_security_share_pct"],
                    "breaking_conditions": robustness["breaking_conditions"],
                }
            )
            print(
                f"   [GOVERNED] {s_name:<30} replay={replay_res['replay_status']:<11} "
                f"net={indep_val['metrics']['net_return_pct']:>+6.2f}% calmar={indep_val['metrics']['calmar_ratio']:>4.2f} "
                f"blk_p={indep_val['block_bootstrap_trades'].get('p_value')} "
                f"DSR={indep_val['deflated_sharpe'].get('dsr_probability')} "
                f"PBO={indep_val['pbo_cscv'].get('pbo')}"
            )

        db.commit()

        # Also create archival non-replayable manifest for Phase 11 legacy momentum showcase so audit & UI show why legacy != replayable
        p11_mom = db.execute(
            select(StrategyResearchRun).where(StrategyResearchRun.experiment_group == "CORE_8_STRATEGIES_OOS", StrategyResearchRun.strategy_name == "momentum_continuation")
        ).scalar_one_or_none()
        if p11_mom:
            p11_manifest = build_manifest_payload(
                strategy_name="momentum_continuation_p11_legacy",
                execution_engine_version="phase11_legacy_v1",
                dataset_identifier="NSE_43_YAHOO_1D_2016_2026",
                data_source="yahoo_finance_delayed",
                dataset_start_date=ds_start_s,
                dataset_end_date=ds_end_s,
                universe_definition="Phase 11 Legacy 43 Active Equities (archival)",
                constituent_version="legacy_2026_snapshot",
                corporate_action_policy="yahoo_split_dividend_adjusted_no_pit_gate",
                slippage_assumptions={"slippage_multiplier": 1.0},
                entry_exit_rules={"same_bar_trailing_lookahead": True, "gap_stops": False},
                optimization_params=dict(p11_mom.frozen_params or {}),
                train_period=train_p,
                val_period="unpurged_inner_val",
                test_period=test_p,
                purge_embargo_config={"purge_bars": 0, "embargo_bars": 0},
                integrity_classification="SURVIVORSHIP_BIASED",
                universe_completeness_score=pit_summary["universe_completeness_score"],
                random_seed=42,
                experiment_id="EXP-P11-LEGACY-MOMENTUM",
            )
            rep_leg = replay_experiment_deterministically(p11_manifest, {}, [], {})
            db.add(
                ResearchExperimentManifest(
                    run_id=p11_mom.id,
                    **p11_manifest,
                    replay_status=rep_leg["replay_status"],
                    replay_notes=rep_leg["notes"],
                    independent_validation={},
                    robustness_summary={},
                )
            )
            db.commit()

        print("4. Running Read-Only Automated Research Audit Service...")
        audit_res = run_automated_research_audit(db)
        print(f"   Audit {audit_res['audit_run_id']}: {audit_res['total_findings']} findings ({audit_res['blocking_findings_count']} blocking) | {audit_res['severity_counts']}")

        print("5. Initializing Conservative Strategy Lifecycle Governance Records (ZERO Auto-Promotion)...")
        lifecycle_summaries = []
        all_manifests = db.execute(select(ResearchExperimentManifest).where(ResearchExperimentManifest.execution_engine_version == "phase13_causal_v1")).scalars().all()
        for m in all_manifests:
            block_cnt = len(
                db.execute(
                    select(ResearchAuditFinding.id).where(
                        ResearchAuditFinding.audit_run_id == audit_res["audit_run_id"],
                        ResearchAuditFinding.blocks_promotion == True,  # noqa: E712
                        (ResearchAuditFinding.strategy_name == m.strategy_name) | (ResearchAuditFinding.strategy_name.is_(None)),
                    )
                ).scalars().all()
            )
            m_dict = {
                "experiment_id": m.experiment_id,
                "execution_engine_version": m.execution_engine_version,
                "integrity_classification": m.integrity_classification,
                "universe_completeness_score": m.universe_completeness_score,
                "replay_status": m.replay_status,
            }
            gates = evaluate_all_13_promotion_gates(m_dict, m.independent_validation, m.robustness_summary, blocking_audit_findings_count=block_cnt)
            gov = StrategyGovernanceRecord(
                strategy_name=m.strategy_name,
                lifecycle_stage="RESEARCH",
                current_manifest_id=m.experiment_id,
                latest_validation_summary=m.independent_validation.get("metrics", {}),
                promotion_gates_result=gates,
                blocking_findings_count=block_cnt,
                approved_by="governance_system_init",
                approval_notes=f"Initialized strictly in RESEARCH (passed {gates['passed_count']}/{gates['total_gates']} gates; zero auto-promotion).",
            )
            db.add(gov)
            db.add(
                StrategyLifecycleTransition(
                    strategy_name=m.strategy_name,
                    from_stage="NONE",
                    to_stage="RESEARCH",
                    decision="INITIALIZED",
                    actor_email="system@aegisquant.local",
                    actor_role="admin",
                    manifest_id=m.experiment_id,
                    evidence_summary=f"Phase 13 governance init: {gates['passed_count']}/{gates['total_gates']} promotion gates passed; failed: {', '.join(gates['failed_gates'])}",
                    gate_failures=gates["failed_gates"],
                )
            )
            lifecycle_summaries.append(
                {
                    "strategy_name": m.strategy_name,
                    "lifecycle_stage": "RESEARCH",
                    "gates_passed": f"{gates['passed_count']}/{gates['total_gates']}",
                    "failed_gates": gates["failed_gates"],
                    "blocking_findings_count": block_cnt,
                }
            )
            print(f"   [LIFECYCLE] {m.strategy_name:<30} stage=RESEARCH gates={gates['passed_count']}/{gates['total_gates']} blocking={block_cnt}")

        db.commit()

        out_payload = {
            "preserved_counts": {"phase11": int(p11_cnt or 0), "phase12": int(p12_cnt or 0)},
            "pit_summary": pit_summary,
            "benchmarks": aligned_benchmarks,
            "governed_strategies": governed_summaries,
            "lifecycle_summary": lifecycle_summaries,
            "audit_summary": audit_res,
        }
        Path("/tmp/phase13_governance_results.json").write_text(json.dumps(out_payload, indent=2))
        print("\nSaved complete Phase 13 governance dataset -> /tmp/phase13_governance_results.json")
    finally:
        db.close()


if __name__ == "__main__":
    main()
