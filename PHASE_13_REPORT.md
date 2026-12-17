# AEGISQUANT AI — PHASE 13 REPORT
## Research Governance, Reproducibility & Independent Validation

**Date:** 2026-12-15  
**Repository:** `/Users/javedsayed/Downloads/trade`  
**Live Execution Flag:** `ALLOW_LIVE_EXECUTION=false` (verified enforced)  
**Legacy Data Preservation:** Phase 11 (`37` runs) & Phase 12 (`42` runs) preserved 100% untouched; **9** immutable Phase 13 manifests (`8` causal governed + `1` legacy archival) persisted cleanly.

---

## 1. Verified Facts

- **Reproducibility Engine**: Implemented `ResearchExperimentManifest` in [models.py](file:///Users/javedsayed/Downloads/trade/backend/app/db/models.py) and deterministic replay verification in [reproducibility.py](file:///Users/javedsayed/Downloads/trade/backend/app/quant/governance/reproducibility.py). All **8/8** `phase13_causal_v1` experiments achieved `replay_status = EXACT_MATCH` (`0` trade differences, `0.0` metric delta).
- **Point-in-Time Registry**: Implemented NSE/BSE constituent, corporate-event & history completeness ledger `PointInTimeUniverseRecord` (`62` tracked records) in [pit_universe.py](file:///Users/javedsayed/Downloads/trade/backend/app/quant/governance/pit_universe.py).
- **Independent Validation & Attribution**: Implemented [independent_validation.py](file:///Users/javedsayed/Downloads/trade/backend/app/quant/governance/independent_validation.py) completely decoupled from `_entry_score_for_strategy`, calculating Circular Block Bootstrap CI (`block_size=5`), Bailey & López de Prado (2014) Deflated Sharpe Ratio (DSR), CSCV Probability of Backtest Overfitting (PBO), Calmar ratio, drawdown duration (bars), 6-dimension attribution, and identical-date aligned benchmarks (including `NIFTY50`, `NIFTY500`, `EW_UNIVERSE`, `CASH_ZERO_RETURN`, sector indices).
- **Automated Robustness & Governance**: Implemented 4-axis [robustness_lab.py](file:///Users/javedsayed/Downloads/trade/backend/app/quant/governance/robustness_lab.py) (including `+1` bar delayed entry), 13-gate lifecycle state machine [lifecycle.py](file:///Users/javedsayed/Downloads/trade/backend/app/quant/governance/lifecycle.py) with RBAC-protected transitions (`admin`/`analyst`), read-only [audit_service.py](file:///Users/javedsayed/Downloads/trade/backend/app/quant/governance/audit_service.py), API router [quant_governance.py](file:///Users/javedsayed/Downloads/trade/backend/app/api/v1/quant_governance.py), and Quant Lab **Governance & Replay (P13)** tab in [page.tsx](file:///Users/javedsayed/Downloads/trade/frontend/src/app/quant/page.tsx).

---

## 2. Measured Results (`2022-12-13` → `2026-12-11`, `987` OOS Bars, ₹1,000,000 Initial Capital)

| Strategy (`Manifest ID`) | Replay | Net % | Calmar | Block Boot `p` (`b=5`) | DSR Prob | CSCV PBO | Top-3 Share | Gates Passed | Stage |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `momentum_continuation` (`EXP-...-A85C6B8D`) | `EXACT_MATCH` | `+95.59%` | `0.78` | `0.0200` | `0.9417` | `0.9429` | `94.96%` | `9/13` | `RESEARCH` |
| `sector_relative_strength` (`EXP-...-0076E8B8`) | `EXACT_MATCH` | `+69.18%` | `0.64` | `0.0487` | `0.9159` | `0.9571` | `129.67%` | `7/13` | `RESEARCH` |
| `multi_timeframe_confirmation` (`EXP-...-FA415005`) | `EXACT_MATCH` | `+59.22%` | `0.60` | `0.0533` | `0.8579` | `0.6714` | `59.52%` | `7/13` | `RESEARCH` |
| `trend_following` (`EXP-...-414B9FE5`) | `EXACT_MATCH` | `+49.48%` | `0.40` | `0.0793` | `0.8128` | `0.5571` | `108.61%` | `7/13` | `RESEARCH` |
| `vol_contraction_expansion` (`EXP-...-F875AD30`) | `EXACT_MATCH` | `+33.00%` | `0.26` | `0.1887` | `0.5698` | `0.3143` | `125.51%` | `6/13` | `RESEARCH` |
| `longer_horizon_swing` (`EXP-...-54BD2625`) | `EXACT_MATCH` | `+19.37%` | `0.16` | `0.2180` | `0.4767` | `0.9000` | `205.20%` | `4/13` | `RESEARCH` |
| `mean_reversion` (`EXP-...-64CC7A19`) | `EXACT_MATCH` | `-10.21%` | `-0.11` | `0.7647` | `0.1283` | `0.7857` | `97.92%` | `4/13` | `RESEARCH` |
| `breakout_confirmation` (`EXP-...-2A4B4DFC`) | `EXACT_MATCH` | `-21.70%` | `-0.13` | `0.7180` | `0.0153` | `0.0286` | `91.52%` | `4/13` | `RESEARCH` |

**Audit Run `AUD-A3332053CF`**: Produced **23** machine-readable findings (**21** promotion-blocking: `1 CRITICAL`, `11 HIGH`, `9 MEDIUM`; plus `1 LOW`, `1 INFO`). Zero strategies are eligible for promotion (`0/8` pass all `13` gates).

---

## 3. Incomplete Evidence

- **Point-in-Time Constituent Coverage**: `7` delisted/merged historical NSE names (`DHFL`, `RELCAPITAL`, `HDFC`, `LTI`, `MINDTREE`, `INFRATEL`, `PVR`) and `5` renamed/demerged legacy tickers lack Yahoo historical OHLCV (`0` bars).
- **BSE Cash Feed**: `BOM_EQUITY_FEED` (`0` bars) is `UNVERIFIED`; `SENSEX` DB index has `804` bars starting `2023-09-04` (`INCOMPLETE_HISTORY` vs `2,467`-bar NSE window).
- **Intraday Tick / L2 Microstructure**: Only delayed EOD (`1d`) candles are validated across the 10-year window.

---

## 4. Assumptions

- Indian equity delivery brokerage (`0.03%` capped at `₹20`), STT (`0.10%` buy/sell), NSE txn (`0.00325%`), SEBI (`0.0001%`), Stamp (`0.015%` buy), GST (`18%`), DP sell charge (`₹15.93`), plus cap-tier spread + square-root market-impact slippage (`IndianSegmentCostConfig`).
- Fixed ₹1,000,000 initial cash without margin leverage (`max_positions=5`).
- CSCV PBO evaluates overfitting sensitivity across the `6`–`9` `(holding_days, atr_stop_mult)` OOS parameter combinations while frozen inner-validation params remain isolated in `2020-06-23..2022-11-07`.

---

## 5. Known Limitations

1. Every historical experiment on the 43-stock active NSE roster remains classified **`SURVIVORSHIP_BIASED`** (`completeness_score = 0.7803`).
2. `EW_UNIVERSE` (`+133.44%`, Sharpe `1.50`, Calmar `1.48`), `NIFTYPHARMA` (`+136.17%`), `NIFTYAUTO` (`+121.95%`), and `NIFTYMIDCAP100` (`+100.57%`) outperformed every active AegisQuant strategy over `2022-12-13..2026-12-11`.
3. `momentum_continuation` achieves `DSR = 0.9417` (< `0.95` multiple-testing hurdle) and `CSCV PBO = 0.9429`, with `94.96%` top-3 profit concentration.

---

## 6. Recommendations

- Keep **all 8 strategies in `RESEARCH`** (or transition `mean_reversion` / `breakout_confirmation` cleanly to `REJECTED` via analyst governance workflow); promote **zero** strategies to `PAPER_TRIAL` or live execution.
- Complete PIT ingestion of licensed NSE Bhavcopy + dead ISINs + quarterly index constituent snapshots before revisiting paper promotion gates.
- Detailed sub-reports: [RESEARCH_REPRODUCIBILITY_REPORT.md](file:///Users/javedsayed/Downloads/trade/RESEARCH_REPRODUCIBILITY_REPORT.md), [POINT_IN_TIME_DATA_AUDIT.md](file:///Users/javedsayed/Downloads/trade/POINT_IN_TIME_DATA_AUDIT.md), [INDEPENDENT_VALIDATION_REPORT.md](file:///Users/javedsayed/Downloads/trade/INDEPENDENT_VALIDATION_REPORT.md), [STRATEGY_GOVERNANCE_POLICY.md](file:///Users/javedsayed/Downloads/trade/STRATEGY_GOVERNANCE_POLICY.md), [PHASE_14_READINESS.md](file:///Users/javedsayed/Downloads/trade/PHASE_14_READINESS.md).
