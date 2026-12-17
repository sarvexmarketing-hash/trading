# PHASE 14 READINESS & RISK-GOVERNED ROADMAP

**Status Date:** 2026-12-15  
**Current Release State:** Phase 13 Research Governance Complete (`ALLOW_LIVE_EXECUTION=false`)  
**Paper-Trading Promotion Decision:** **HOLD — 0/8 Strategies Approved**

---

## 1. Verified Facts

- All historical research runs (**37** Phase 11 + **42** Phase 12) remain untouched and queryable.
- All **8** Phase 13 causal strategies have immutable `ResearchExperimentManifest` records verified at **`replay_status = EXACT_MATCH`**.
- **62** NSE/BSE securities and constituent events are audited inside `pit_universe_registry`, enforcing honest `SURVIVORSHIP_BIASED` labeling (`completeness_score = 0.7803`).
- Backend RBAC (`admin`/`analyst`), PostgreSQL 16 + Alembic revision `fb86f68425f1 (head)`, automated read-only audit (`23` findings, `21` blocking), and Quant Lab **Governance & Replay (P13)** UI are operational and tested.

---

## 2. Measured Readiness Metrics

| Readiness Criterion | Current Measurement | Phase 14 Target |
| :--- | :--- | :--- |
| Deterministic Experiment Replay | `8/8` (`100%`) `EXACT_MATCH` | Maintain `100%` + snapshot-pinned DB queries |
| PIT Universe Classification | `SURVIVORSHIP_BIASED` (`0.7803`) | `POINT_IN_TIME_VERIFIED` (`>= 0.90`, `0` missing dead ISINs) |
| Blocking Audit Findings | `21` blocking findings (`AUD-A3332053CF`) | `0` unresolved `CRITICAL`/`HIGH` findings on candidate strategies |
| Strategies Passing All 13 Gates | `0 / 8` (highest `momentum_continuation` at `9/13`) | `>= 1` strategy passing `13/13` gates + `DSR >= 0.95` + `PBO <= 0.50` |
| Benchmark Relative Standing | All `8` trail `EW_UNIVERSE` (`+133.44%`, Sharpe `1.50`) | Positive net Sharpe & Calmar excess over `NIFTY50`, `NIFTY500`, and `EW_UNIVERSE` |

---

## 3. Incomplete Evidence Blocking Phase 14 Paper Allocation

1. Licensed NSE point-in-time Bhavcopy + dead/merged constituents (`DHFL`, `RELCAPITAL`, `HDFC`, `LTI`, `MINDTREE`, `INFRATEL`, `PVR`) + quarterly historical index membership snapshots.
2. Live/intraday NSE bid-ask spread and orderbook depth validation (currently limited to Yahoo delayed daily bars).
3. Calendar-year consistent alpha: no existing strategy remained profitable in `2025–2026` (`F3` & `F4`) after 2023–2024 small/mid-cap beta cooled.

---

## 4. Assumptions

- Paper-trading simulation remains strictly virtual (`ALLOW_LIVE_EXECUTION=false`).
- Any newly researched alpha signal must receive a brand-new manifest ID and must never modify prior Phase 11–13 records.

---

## 5. Known Limitations

- Current rule-based and ML daily equity strategies harvest equity momentum beta concentrated in single-sector booms (`Financial Services` capital-market stocks `BSE`/`MCX`) while lagging simple equal-weight diversification (`EW_UNIVERSE`).

---

## 6. Phase 14 Engineering & Quant Priorities

1. **Ingest True PIT NSE Archive + BSE `.BO` History**: Populate `historical_candles` for delisted/merged ISINs (`effective_to` enforced) and quarterly index constituent dates until `pit_universe_registry` reaches `POINT_IN_TIME_VERIFIED`.
2. **Dataset Version Tagging**: Add immutable `dataset_snapshot_id` partitioning/filtering on `historical_candles` so live daily ingestion never drifts historical experiment replay.
3. **Calendar-Year + DSR + PBO Gate Tightening**: Add `DSR >= 0.95`, `CSCV PBO <= 0.50`, calendar-year fold consistency, and `EW_UNIVERSE` benchmark hurdle to [lifecycle.py](file:///Users/javedsayed/Downloads/trade/backend/app/quant/governance/lifecycle.py).
4. **Portfolio Risk-Adjusted Cross-Regime Research**: Test cross-asset risk parity / volatility-scaled momentum & quality-value factor diversification explicitly designed to preserve capital during `2025–2026`-style sideways/choppy regimes (`F3–F4`) rather than chasing narrow outlier concentration.
