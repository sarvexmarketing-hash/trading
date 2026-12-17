# STRATEGY GOVERNANCE POLICY & LIFECYCLE SPECIFICATION (PHASE 13)

**Modules:** [lifecycle.py](file:///Users/javedsayed/Downloads/trade/backend/app/quant/governance/lifecycle.py) · [audit_service.py](file:///Users/javedsayed/Downloads/trade/backend/app/quant/governance/audit_service.py) · [quant_governance.py](file:///Users/javedsayed/Downloads/trade/backend/app/api/v1/quant_governance.py)

---

## 1. Verified Facts

### Lifecycle State Machine
Every strategy governed by AegisQuant must follow an explicit, audited lifecycle:

`RESEARCH` -> `VALIDATION_PENDING` -> `RESEARCH_CANDIDATE` -> `PAPER_TRIAL` -> `PAPER_VALIDATED` (or `REJECTED` / `RETIRED`)

- **No Automatic Progression**: All Phase 11, Phase 12, and Phase 13 strategies initialize in `RESEARCH`.
- **RBAC Enforcement**: Lifecycle transitions and manual audit runs require JWT roles `admin` or `analyst` (`403 Forbidden` for `viewer`/`trader`).
- **Immutable Audit Ledger**: Every transition attempt—including `BLOCKED` rejections returning HTTP `422`—is appended to `strategy_lifecycle_transitions` with actor identity, role, manifest ID, documented justification (`>= 10` chars), and exact `gate_failures`.

### The 13 Mandatory Promotion Gates (`evaluate_all_13_promotion_gates`)

| # | Gate | Strict Threshold / Condition | Current Best Strategy Status (`momentum_continuation`) |
| :---: | :--- | :--- | :--- |
| 1 | `1_data_integrity` | `0` blocking audit findings & valid integrity class | **FAIL** (`5` blocking audit findings, `SURVIVORSHIP_BIASED`) |
| 2 | `2_pit_universe_completeness` | `POINT_IN_TIME_VERIFIED` & score `>= 0.90` | **FAIL** (`SURVIVORSHIP_BIASED`, score `0.7803`) |
| 3 | `3_causal_execution` | `phase12_causal_v1` or `phase13_causal_v1` | PASS (`phase13_causal_v1`) |
| 4 | `4_minimum_trade_count` | `>= 50` OOS trades | PASS (`354`) |
| 5 | `5_oos_performance` | Net `>= 10.0%` AND Sharpe `>= 0.90` | PASS (`+95.59%`, `0.95`) — **0/7 other strategies pass** |
| 6 | `6_confidence_intervals` | Circular Block Boot (`b=5`) `CI_low > 0` & `p <= 0.02` | PASS (`+0.0717%`, `p=0.02`) — **0/7 other strategies pass** |
| 7 | `7_benchmark_relative` | Positive excess vs `NIFTY50` identical dates | PASS (`+56.29%` vs NIFTY 50; note: fails vs `EW_UNIVERSE` `-37.85%`) |
| 8 | `8_max_drawdown` | `<= 18.0%` OOS Max Drawdown | **FAIL** (`23.83% > 18.0%`) |
| 9 | `9_fold_consistency` | `>= 75%` chronological folds profitable | Wait: trade-chunk folds `3/4` vs date-chunk `2/4` in Phase 12 (`F3=-0.94%`, `F4=-7.71%`) |
| 10 | `10_concentration` | Top-3 share `<= 55%` & `excl_top3 > 15%` (`p <= 0.05`) | **FAIL** (`top3=94.96%`, `excl_top3=+8.55%`) |
| 11 | `11_cost_sensitivity` | Net `>= 5.0%` under `3.0x` slippage stress | PASS (`+70.66%`; driven by top-3 survivors) |
| 12 | `12_parameter_stability` | Neighborhood Sharpe std `<= 0.35` | PASS (`0.101`) |
| 13 | `13_reproducibility` | `replay_status == EXACT_MATCH` | PASS (`EXACT_MATCH`) |

---

## 2. Measured Results

- **Promotable Strategies Today:** **`0 / 8`**
  - `momentum_continuation`: `9/13` passed (`4` failed: `1_data_integrity`, `2_pit_universe_completeness`, `8_max_drawdown`, `10_concentration`)
  - `sector_relative_strength`, `multi_timeframe_confirmation`, `trend_following`: `7/13` passed (`6` failed)
  - `vol_contraction_expansion`: `6/13` passed (`7` failed)
  - `longer_horizon_swing`, `breakout_confirmation`, `mean_reversion`: `4/13` passed (`9` failed)

---

## 3. Incomplete Evidence & Missing-Data Policy

- If any metric (e.g., DSR, Block CI, `3x` stress run, or manifest/robustness artifact) is missing or `UNAVAILABLE`, `evaluate_all_13_promotion_gates` forces `passed = False` (`UNAVAILABLE_BLOCKED`), preventing promotion.
- Historical Phase 11 runs lack deterministic replay capability and are permanently blocked from governance promotion (`EXP-P11-LEGACY-MOMENTUM`).

---

## 4. Assumptions

- `require_point_in_time_verified = True` and `require_causal_execution = True` remain hardcoded defaults in `PromotionGateConfig`.
- Note on Gate 9 (`9_fold_consistency`): `compute_comprehensive_metrics` splits trades into equal-trade-count quartiles (`F1..F4`), where unequal trade counts across years allowed `3/4` trade-quartiles vs `2/4` calendar-year folds (`2025` & `2026` negative) in `momentum_continuation`. Gate 9 should additionally enforce calendar-year fold positivity in Phase 14!

---

## 5. Known Limitations

- `ALLOW_LIVE_EXECUTION` remains hardcoded `false` across backend settings and ignored by governance state transitions (even `PAPER_VALIDATED` authorizes simulated tracking only, never live capital routing).

---

## 6. Recommendations

1. Upgrade Gate 9 (`9_fold_consistency`) to require **both** trade-quartile and calendar-year chronological folds positive (`>=75%`), and upgrade Gate 7 to require positive excess against **both** `NIFTY50` and `EW_UNIVERSE`.
2. Require multi-testing `DSR >= 0.95` and `CSCV PBO <= 0.50` as hard Gate 14 & Gate 15 additions in Phase 14.
