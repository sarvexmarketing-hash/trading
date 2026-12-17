# PHASE 15 READINESS & INSTITUTIONAL DATA UPGRADE PLAN

**Date:** 2026-12-15  
**Current Infrastructure State:** Phase 14 Complete (`ALLOW_LIVE_EXECUTION=false`, `auto_corrected=false`)  
**Current Dataset Grade:** `SURVIVORSHIP_BIASED` (`SNAP-NSE-10Y-YAHOO-V1`, Completeness `0.7803`)

---

## 1. What Is Ready & Operational Today

- All **9** Phase 14 infrastructure tables migrated cleanly via Alembic (`d37beff3b04c (head)`).
- Immutable SHA-256 raw archive vault with `chmod 0o444` file locking, corruption/schema rejection, and safe reprocessing.
- Permanent ISIN + exchange `SecurityMaster` (`60` entities, `57` ISINs) with point-in-time `SecuritySymbolHistory` lookup (`resolve_security_pit`).
- Historical index membership date intervals (`75` rows), corporate actions ledger (`12` events + `240` dual raw/adjusted bars with anti-double-adjustment), 11-check non-destructive reconciliation (`22` issues logged in `REC-76F69FA94C`, `ohlc_errors=0`, `duplicate_candles=0`), and immutable snapshots (`SNAP-NSE-10Y-YAHOO-V1`) bound cleanly to Phase 13 manifests (`EXP-P14-MOMENTUM-SNAP-V1` verified `EXACT_MATCH`).

---

## 2. Hard Data Blockers Remaining Before `POINT_IN_TIME_VERIFIED` Status

1. **Unconfigured Official Exchange Feeds**:
   - `nse_cm_bhavcopy_official`: `UNCONFIGURED_REQUIRES_LICENSE`
   - `bse_eq_bhavcopy_official`: `UNCONFIGURED_REQUIRES_LICENSE`
   - `nse_indices_pit_constituents`: `UNCONFIGURED_REQUIRES_LICENSE`
2. **Delisted & Pre-Merger OHLCV Gap**:
   - `11` delisted/merged/renamed/demerged NSE entities flagged by reconciliation (`DELISTED_COVERAGE_GAP`) still have `0` historical OHLCV bars on Yahoo Finance (`DHFL`, `RELCAPITAL`, `HDFC`, `LTI`, `MINDTREE`, `INFRATEL`, `PVR`, etc.).
3. **Missing Broad Index Constituents & Missing ISINs**:
   - `NIFTY 200`, `NIFTY 500`, and `SENSEX` historical constituent rosters remain `UNAVAILABLE`.
   - `YESBANK`, `ZEEL`, and `IDEA` remain flagged `SYMBOL_MAPPING_ERROR` for missing NSDL/CDSL ISINs.

---

## 3. Recommended Phase 15 Roadmap

1. **Authorized Historical Archive Ingestion**: Drop licensed NSE CM UDiFF & BSE Bhavcopy CSVs + NSE Corporate Actions + NSE Indices historical constituent snapshots into `raw_vault.py`, verify SHA-256 checksums, and reprocess cleanly into `raw_adjusted_ohlcv_bars`.
2. **Close `DELISTED_COVERAGE_GAP` & `SYMBOL_MAPPING_ERROR`**: Verify every historical NIFTY 50 / 100 / 200 / 500 & SENSEX member has valid OHLCV up to `delisting_date` and permanent ISIN assigned (`YESBANK`, `ZEEL`, `IDEA`).
3. **Mint First `POINT_IN_TIME_VERIFIED` Snapshot (`>= 0.90` completeness)** and re-evaluate Phase 13 strategy lifecycle gates against unbiased historical universes before considering `PAPER_TRIAL` promotion.
