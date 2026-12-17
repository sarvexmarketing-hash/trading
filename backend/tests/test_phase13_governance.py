"""Phase 13 Deterministic Tests for Governance, Reproducibility, PIT Universe, Validation & Auditing.

Uses strictly isolated SYNTHETIC_ADVERSARIAL_FIXTURE frames & test SQLite DB.
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from app.core.security import create_access_token, hash_password
from app.db.models import (
    PointInTimeUniverseRecord,
    ResearchExperimentManifest,
    StrategyGovernanceRecord,
    User,
)
from app.quant.governance.audit_service import run_automated_research_audit
from app.quant.governance.independent_validation import (
    compute_benchmark_curve_metrics,
    compute_cscv_pbo,
    compute_deflated_sharpe_ratio,
    evaluate_trades_independently,
    moving_block_bootstrap_ci,
)
from app.quant.governance.lifecycle import evaluate_all_13_promotion_gates, validate_lifecycle_transition
from app.quant.governance.pit_universe import filter_pit_eligible_symbols, summarize_pit_registry
from app.quant.governance.reproducibility import (
    build_manifest_payload,
    compute_manifest_config_hash,
    replay_experiment_deterministically,
)
from app.quant.research.causal_engine import CausalExecutionConfig, prepare_causal_symbol_frame, run_causal_simulation
from app.quant.research.costs import IndianSegmentCostConfig, compute_leg_cost_breakdown

IST = ZoneInfo("Asia/Kolkata")


def _synthetic_ohlcv(start_iso: str, n: int, drift: float = 0.001, seed: int = 10) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dts = []
    cur = datetime.fromisoformat(start_iso).replace(tzinfo=IST)
    while len(dts) < n:
        if cur.weekday() < 5 and (cur.month, cur.day) not in ((1, 26), (8, 15), (10, 2)):
            dts.append(cur)
        cur += timedelta(days=1)

    rets = rng.normal(drift, 0.012, size=n)
    close = 1000.0 * np.cumprod(1.0 + rets)
    return pd.DataFrame(
        {
            "timestamp": dts,
            "open": close * (1.0 + rng.normal(0.0, 0.002, size=n)),
            "high": close * 1.01,
            "low": close * 0.99,
            "close": close,
            "volume": np.full(n, 450_000),
            "data_freshness": "DELAYED",
        }
    )


def test_manifest_consistency_and_deterministic_replay():
    df_a = _synthetic_ohlcv("2023-01-02", 260, drift=0.002, seed=1)
    df_b = _synthetic_ohlcv("2023-01-02", 260, drift=-0.0005, seed=2)
    nifty_map = {ts: float(18000 + i * 3) for i, ts in enumerate(df_a["timestamp"])}
    dev_cutoff = df_a["timestamp"].iloc[170]
    frames = {
        "SYN_A": ("IT", "NIFTY 50", "NIFTY 50", prepare_causal_symbol_frame(df_a, nifty_map, dev_cutoff, purge_bars=20)),
        "SYN_B": ("Banking", "NIFTY 50", "NIFTY 50", prepare_causal_symbol_frame(df_b, nifty_map, dev_cutoff, purge_bars=20)),
    }
    oos_start, oos_end = df_a["timestamp"].iloc[180], df_a["timestamp"].iloc[-1]
    opt = {"holding_days": 15, "atr_stop_mult": 2.5, "exit_mode": "ATR_TRAILING"}

    summary, trades = run_causal_simulation(
        "momentum_continuation",
        frames,
        oos_start,
        oos_end,
        holding_days=opt["holding_days"],
        exit_mode=opt["exit_mode"],
        atr_stop_mult=opt["atr_stop_mult"],
        exec_cfg=CausalExecutionConfig(),
    )

    m1 = build_manifest_payload(
        strategy_name="momentum_continuation",
        execution_engine_version="phase13_causal_v1",
        dataset_identifier="SYNTH_TEST_DS",
        data_source="synthetic_fixture",
        dataset_start_date="2023-01-02",
        dataset_end_date="2024-01-10",
        universe_definition="2 Synthetic Equities",
        constituent_version="v1",
        corporate_action_policy="split_adj",
        slippage_assumptions={"slippage_multiplier": 1.0, "spread_multiplier": 1.0, "max_participation_rate": 0.05},
        entry_exit_rules={"enforce_next_bar_open": True, "enforce_conservative_gap_stops": True, "enforce_stop_before_target": True, "enforce_prior_bar_trailing": True, "delay_entry_bars": 0},
        optimization_params=opt,
        train_period="2023-01-02..2023-09-01",
        val_period="2023-06-01..2023-08-15",
        test_period=f"{oos_start.date().isoformat()}..{oos_end.date().isoformat()}",
        purge_embargo_config={"purge_bars": 20, "embargo_bars": 25},
        integrity_classification="PARTIALLY_VERIFIED",
        universe_completeness_score=0.95,
        random_seed=42,
    )
    assert compute_manifest_config_hash(m1) == m1["config_hash"]
    tampered = {**m1, "random_seed": 99}
    assert compute_manifest_config_hash(tampered) != m1["config_hash"]

    replay = replay_experiment_deterministically(m1, summary, trades, frames)
    assert replay["replay_status"] == "EXACT_MATCH"
    assert replay["trade_ledger_match"] is True
    assert replay["metric_diffs"]["net_return_pct_diff"] == 0.0

    # Legacy manifest explicitly reports NON_REPLAYABLE_LEGACY
    m_leg = {**m1, "execution_engine_version": "phase11_legacy_v1"}
    rep_leg = replay_experiment_deterministically(m_leg, summary, trades, frames)
    assert rep_leg["replay_status"] == "NON_REPLAYABLE_LEGACY"


def test_future_mutation_invariance_and_purge_boundary():
    df = _synthetic_ohlcv("2022-01-03", 280, drift=0.001, seed=5)
    nifty_map = {ts: 17500.0 + i for i, ts in enumerate(df["timestamp"])}
    dev_cutoff = df["timestamp"].iloc[190]

    f_orig = prepare_causal_symbol_frame(df.copy(), nifty_map, dev_cutoff_date=dev_cutoff, purge_bars=20)
    df_mut = df.copy()
    df_mut.loc[df_mut["timestamp"] > dev_cutoff, ["open", "high", "low", "close"]] *= 4.0
    f_mut = prepare_causal_symbol_frame(df_mut, nifty_map, dev_cutoff_date=dev_cutoff, purge_bars=20)

    mask = f_orig["timestamp"] <= dev_cutoff
    np.testing.assert_allclose(f_orig.loc[mask, "ml_prob_15d"].values, f_mut.loc[mask, "ml_prob_15d"].values, atol=1e-12)


def test_pit_universe_validity_and_missing_data_classification():
    records = [
        {"exchange": "NSE", "symbol": "RELIANCE", "listing_status": "ACTIVE", "data_status": "PARTIALLY_VERIFIED", "valid_from": "2016-12-19", "valid_to": None, "completeness_score": 1.0},
        {"exchange": "NSE", "symbol": "ETERNAL", "listing_status": "ACTIVE", "data_status": "INCOMPLETE_HISTORY", "valid_from": "2021-07-23", "valid_to": None, "completeness_score": 0.54},
        {"exchange": "NSE", "symbol": "DHFL", "listing_status": "DELISTED", "data_status": "SURVIVORSHIP_BIASED", "valid_from": "2006-01-01", "valid_to": "2021-06-14", "completeness_score": 0.0},
        {"exchange": "BSE", "symbol": "BOM_EQUITY_FEED", "listing_status": "ACTIVE", "data_status": "UNVERIFIED", "valid_from": None, "valid_to": None, "completeness_score": 0.0},
    ]
    pre_ipo = filter_pit_eligible_symbols(records, "2019-05-01")
    assert "RELIANCE" in pre_ipo and "ETERNAL" not in pre_ipo and "BOM_EQUITY_FEED" not in pre_ipo
    post_delist = filter_pit_eligible_symbols(records, "2022-01-01")
    assert "DHFL" not in post_delist and "ETERNAL" in post_delist

    summary = summarize_pit_registry(records)
    # Must NEVER return POINT_IN_TIME_VERIFIED when SURVIVORSHIP_BIASED / UNVERIFIED exist
    assert summary["dataset_integrity_classification"] == "SURVIVORSHIP_BIASED"


def test_benchmark_alignment_costs_concentration_and_bootstrap_reproducibility():
    df = _synthetic_ohlcv("2024-01-02", 120, drift=0.001, seed=11)
    bm = compute_benchmark_curve_metrics("TEST_BM", df[["timestamp", "close"]], "2024-02-01", "2024-05-15")
    assert bm["available"] is True
    assert bm["start_date"] >= "2024-02-01" and bm["end_date"] <= "2024-05-15"
    assert compute_benchmark_curve_metrics("MISSING_BM", None, "2024-02-01", "2024-05-15")["status"] == "UNAVAILABLE"

    # Transaction cost verification (STT + Stamp + Exchange + SEBI + Brokerage + GST + DP)
    cost_buy = compute_leg_cost_breakdown(100_000.0, "BUY", IndianSegmentCostConfig.delivery_standard(), "NIFTY 50")
    cost_sell = compute_leg_cost_breakdown(100_000.0, "SELL", IndianSegmentCostConfig.delivery_standard(), "NIFTY 50")
    assert cost_buy["stt_inr"] == 100.0
    assert cost_buy["stamp_duty_inr"] == 15.0
    assert cost_sell["dp_charge_inr"] == 15.93

    # Block Bootstrap determinism + DSR/PBO unavailable handling
    b1 = moving_block_bootstrap_ci([1.2, -0.4, 2.1, 0.8, -0.9, 1.5, 0.6, 1.1, -0.2, 0.9, 1.4, -0.6], block_size=4, seed=42)
    b2 = moving_block_bootstrap_ci([1.2, -0.4, 2.1, 0.8, -0.9, 1.5, 0.6, 1.1, -0.2, 0.9, 1.4, -0.6], block_size=4, seed=42)
    assert b1 == b2 and b1["available"] is True

    dsr_unavail = compute_deflated_sharpe_ratio([0.001] * 15, n_trials=10, variance_of_trial_sharpes=None)
    assert dsr_unavail["status"] == "UNAVAILABLE"
    assert compute_cscv_pbo(None)["status"] == "UNAVAILABLE"

    # Concentration attribution check
    trades = [
        {"symbol": "OUTLIER", "sector": "Fin", "regime": "BULL", "exit_reason": "TIME_EXIT", "net_return_pct": 25.0, "gross_pnl_inr": 90000.0, "brokerage_inr": 40.0, "statutory_charges_inr": 250.0, "slippage_inr": 100.0, "net_pnl_inr": 89610.0, "entry_price": 100.0, "quantity": 500},
        {"symbol": "PEER1", "sector": "IT", "regime": "BULL", "exit_reason": "STOP_LOSS", "net_return_pct": -2.0, "gross_pnl_inr": -1000.0, "brokerage_inr": 40.0, "statutory_charges_inr": 200.0, "slippage_inr": 80.0, "net_pnl_inr": -1320.0, "entry_price": 100.0, "quantity": 500},
    ] * 15
    eq = [{"date": f"2025-01-{1+i:02d}", "equity": 1_000_000.0 + i * 2000.0} for i in range(40)]
    val = evaluate_trades_independently("test_conc", trades, eq, {"NIFTY50": bm}, seed=42)
    assert val["attribution"]["top_1_security_share_pct"] > 90.0


def test_promotion_gates_block_missing_and_biased_strategies_and_audit_blocks(client, db_session):
    gates_missing = evaluate_all_13_promotion_gates(None, None, None, blocking_audit_findings_count=0)
    assert gates_missing["eligible_for_promotion"] is False
    ok, reasons = validate_lifecycle_transition("RESEARCH_CANDIDATE", "PAPER_TRIAL", gates_missing, "Attempt advance without data")
    assert ok is False and len(reasons) >= 1

    # Seed analyst user + PIT survivorship gap + biased manifest + governance row in SQLite test DB
    analyst = User(email="gov_analyst@aegisquant.in", full_name="Gov Analyst", hashed_password=hash_password("Secret123!"), role="analyst", is_active=True)
    viewer = User(email="gov_viewer@aegisquant.in", full_name="Gov Viewer", hashed_password=hash_password("Secret123!"), role="viewer", is_active=True)
    db_session.add_all([analyst, viewer])
    db_session.add(
        PointInTimeUniverseRecord(
            exchange="NSE",
            symbol="DHFL_UNIT",
            company_name="DHFL Test",
            historical_sector="Financial Services",
            listing_status="DELISTED",
            data_status="SURVIVORSHIP_BIASED",
            bars_present=0,
            expected_bars=2467,
            completeness_score=0.0,
        )
    )
    m_payload = build_manifest_payload(
        strategy_name="unit_gov_strat",
        execution_engine_version="phase13_causal_v1",
        dataset_identifier="UNIT_DS",
        data_source="synthetic_fixture",
        dataset_start_date="2020-01-01",
        dataset_end_date="2026-01-01",
        universe_definition="Unit",
        constituent_version="v1",
        corporate_action_policy="none",
        slippage_assumptions={"slippage_multiplier": 1.0},
        entry_exit_rules={"enforce_next_bar_open": True},
        optimization_params={"holding_days": 15, "atr_stop_mult": 2.8, "exit_mode": "ATR_TRAILING"},
        train_period="2020-01-01..2022-01-01",
        val_period="2021-01-01..2022-01-01",
        test_period="2022-01-02..2026-01-01",
        purge_embargo_config={"purge_bars": 20, "embargo_bars": 25},
        integrity_classification="SURVIVORSHIP_BIASED",
        universe_completeness_score=0.5,
        experiment_id="EXP-UNIT-GOV-1",
    )
    db_session.add(
        ResearchExperimentManifest(
            **m_payload,
            replay_status="EXACT_MATCH",
            independent_validation={"metrics": {"net_return_pct": 50.0, "sharpe_ratio": 1.2, "max_drawdown_pct": 12.0, "excess_vs_nifty50_pct": 10.0}, "sample_sufficiency": {"trades": 60}, "attribution": {"top_3_security_share_pct": 30.0}, "benchmarks": {"NIFTY50": {"available": True}}},
            robustness_summary={"A_concentration": {"scenarios": []}, "B_execution_stress": [], "C_parameter_sensitivity": {"fold_stability": [], "sharpe_std": 0.1}},
        )
    )
    db_session.add(
        StrategyGovernanceRecord(
            strategy_name="unit_gov_strat",
            lifecycle_stage="VALIDATION_PENDING",
            current_manifest_id="EXP-UNIT-GOV-1",
        )
    )
    db_session.commit()

    audit_res = run_automated_research_audit(db_session)
    assert audit_res["blocking_findings_count"] >= 1
    assert any(f["category"] == "SURVIVORSHIP_BIAS_DELISTED_MERGED" and f["blocks_promotion"] for f in audit_res["findings"])

    # Viewer role is forbidden (403) from transitioning lifecycle or running audits
    tok_viewer = create_access_token(str(viewer.id), role="viewer")
    r_forbid = client.post(
        "/api/v1/quant/governance/lifecycle/unit_gov_strat/transition",
        json={"target_stage": "RESEARCH_CANDIDATE", "notes": "Viewer should not be allowed"},
        headers={"Authorization": f"Bearer {tok_viewer}"},
    )
    assert r_forbid.status_code == 403

    # Analyst forward transition into RESEARCH_CANDIDATE MUST be BLOCKED (422) by survivorship/blocking findings
    tok_analyst = create_access_token(str(analyst.id), role="analyst")
    r_block = client.post(
        "/api/v1/quant/governance/lifecycle/unit_gov_strat/transition",
        json={"target_stage": "RESEARCH_CANDIDATE", "notes": "Attempt forward promotion despite survivorship bias"},
        headers={"Authorization": f"Bearer {tok_analyst}"},
    )
    assert r_block.status_code == 422
    assert r_block.json()["detail"]["gate_failures"]

    # Documented REJECTED transition by analyst is permitted (200)
    r_reject = client.post(
        "/api/v1/quant/governance/lifecycle/unit_gov_strat/transition",
        json={"target_stage": "REJECTED", "notes": "Rejected formally due to survivorship bias and blocking audit findings."},
        headers={"Authorization": f"Bearer {tok_analyst}"},
    )
    assert r_reject.status_code == 200
    assert r_reject.json()["lifecycle_stage"] == "REJECTED"

    # Public read APIs return persisted data cleanly
    assert client.get("/api/v1/quant/governance/manifests").status_code == 200
    assert client.get("/api/v1/quant/governance/dataset-integrity").status_code == 200
    assert client.get("/api/v1/quant/governance/lifecycle").status_code == 200
    assert client.get("/api/v1/quant/governance/audit").status_code == 200
