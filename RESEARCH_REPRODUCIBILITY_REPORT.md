# RESEARCH REPRODUCIBILITY REPORT (PHASE 13)

**Modules:** [reproducibility.py](file:///Users/javedsayed/Downloads/trade/backend/app/quant/governance/reproducibility.py) · `research_experiment_manifests`  
**Replay API:** `POST /api/v1/quant/governance/manifests/{experiment_id}/replay` (`admin`/`analyst` RBAC)

---

## 1. Verified Facts

- Every governed Phase 13 run persists an immutable `ResearchExperimentManifest` record containing: `experiment_id`, `run_id`, `strategy_name`, `strategy_version`, `execution_engine_version`, `feature_engine_version`, `dataset_identifier`, `data_source`, `dataset_start_date`, `dataset_end_date`, `universe_definition`, `constituent_version`, `corporate_action_policy`, `cost_model_version`, `slippage_assumptions`, `entry_exit_rules`, `optimization_params`, `train_period`, `val_period`, `test_period`, `purge_embargo_config`, `random_seed`, `git_commit_hash`, `runtime_versions` (`Python`, `numpy`, `pandas`, `scikit-learn`, `xgboost`, `lightgbm`, `torch`, `sqlalchemy`, `fastapi`), `integrity_classification`, `universe_completeness_score`, and canonical SHA-256 `config_hash`.
- Replaying a manifest reconstructs `CausalExecutionConfig`, re-applies `random_seed=42`, re-runs `run_causal_simulation(...)`, and compares trade tuples `(symbol, entry_date, exit_date, entry_price, exit_price, quantity, exit_reason)` and metric deltas (`net_return_pct_diff`, `sharpe_ratio_diff`, `sample_size_diff`, `total_costs_inr_diff`).
- Tampering with any field invalidates `compute_manifest_config_hash(...)` (`test_manifest_consistency_and_deterministic_replay` passes, and `run_automated_research_audit` emits `CRITICAL MANIFEST_HASH_INCONSISTENCY` blocking promotion).

---

## 2. Measured Results

| Experiment ID | Strategy | Engine Version | Config Hash (prefix) | Replay Status | Net Return Diff | Trade Match |
| :--- | :--- | :--- | :--- | :--- | ---: | :--- |
| `EXP-MOMENTUM_CONTINUAT-A85C6B8D` | `momentum_continuation` | `phase13_causal_v1` | `60c6e5a3c53a7cf4` | **`EXACT_MATCH`** | `0.0` | `354 / 354` |
| `EXP-SECTOR_RELATIVE_ST-0076E8B8` | `sector_relative_strength` | `phase13_causal_v1` | `d381e6ec6abb401c` | **`EXACT_MATCH`** | `0.0` | `461 / 461` |
| `EXP-MULTI_TIMEFRAME_CO-FA415005` | `multi_timeframe_confirmation` | `phase13_causal_v1` | `2c3924ac58f8ca2f` | **`EXACT_MATCH`** | `0.0` | `296 / 296` |
| `EXP-TREND_FOLLOWING-414B9FE5` | `trend_following` | `phase13_causal_v1` | `039a41be48ff7e59` | **`EXACT_MATCH`** | `0.0` | `284 / 284` |
| `EXP-VOL_CONTRACTION_EX-F875AD30` | `vol_contraction_expansion` | `phase13_causal_v1` | `566451e6a1b5663d` | **`EXACT_MATCH`** | `0.0` | `340 / 340` |
| `EXP-LONGER_HORIZON_SWI-54BD2625` | `longer_horizon_swing` | `phase13_causal_v1` | `386be4886b23ef2b` | **`EXACT_MATCH`** | `0.0` | `398 / 398` |
| `EXP-BREAKOUT_CONFIRMAT-2A4B4DFC` | `breakout_confirmation` | `phase13_causal_v1` | `15a83dfd40e5005e` | **`EXACT_MATCH`** | `0.0` | `366 / 366` |
| `EXP-MEAN_REVERSION-64CC7A19` | `mean_reversion` | `phase13_causal_v1` | `dddbee4c4066feae` | **`EXACT_MATCH`** | `0.0` | `103 / 103` |
| `EXP-P11-LEGACY-MOMENTUM` | `momentum_continuation_p11_legacy` | `phase11_legacy_v1` | archival | **`NON_REPLAYABLE_LEGACY`** | N/A | Archival P11 blocked |

---

## 3. Incomplete Evidence

- **Phase 11 & Early Phase 12 Runs**: Original `37` Phase 11 runs (`CORE_8_STRATEGIES_OOS` etc.) and `42` archival Phase 12 runs were generated before immutable manifests existed and do not store pinned package/seed manifests at run creation time (`EXP-P11-LEGACY-MOMENTUM` explicitly reports `NON_REPLAYABLE_LEGACY`).
- **Mutable Live Yahoo Table**: Because PostgreSQL `historical_candles` does not yet partition dataset snapshots by immutable ingestion version tag, future incremental appends past `2026-12-11` must be clipped at `dataset_end_date` during replay (explicitly enforced via `test_period` date slicing).

---

## 4. Assumptions

- `replay_experiment_deterministically` pins `random_seed=42`, `torch.set_num_threads(1)`, single-threaded XGBoost/LightGBM (`n_jobs=1`), and deterministic sorted symbol iteration (`sorted(...)`).
- Legacy archival records are never re-written or overwritten in PostgreSQL.

---

## 5. Known Limitations

- Cross-architecture hardware changes (e.g., non-ARM64 BLAS or upgraded XGBoost versions) could introduce floating-point drift in tree probabilities for ML strategies (`longer_horizon_swing`); therefore exact bit-identity across OS upgrades cannot be guaranteed without Docker image digests.
- `git_commit_hash` records `None` when the workspace lacks a `.git` repository directory, and is persisted transparently as `null` rather than invented.

---

## 6. Recommendations

- Add `dataset_snapshot_tag` / `ingested_at <= manifest.created_at` immutable timestamp filtering on `historical_candles` before allowing live scheduled ingestion alongside research replay.
- Require `replay_status == "EXACT_MATCH"` as hard promotion Gate 13 in [lifecycle.py](file:///Users/javedsayed/Downloads/trade/backend/app/quant/governance/lifecycle.py).
