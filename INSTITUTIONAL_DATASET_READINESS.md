# INSTITUTIONAL DATASET READINESS REPORT (PHASE 16B)

**Endpoint:** `GET /api/v1/data-foundation/readiness`  
**Preserved V1 Baseline:** `SNAP-NSE-10Y-YAHOO-V1` (`SURVIVORSHIP_BIASED`, `completeness_score = 0.7803`)  
**Target V2 Dataset:** `SNAP-NSE-BSE-LICENSED-V2` -> **`BLOCKED_UNLICENSED`** (`2 / 12` gates `PASSED`)

---

## 1. Top-Level Acceptance Booleans (`GET /api/v1/data-foundation/readiness`)

- `engineering_complete`: **`True`**
- `data_acquisition_complete`: **`False`** (`unified_licensed_bars = 0`)
- `license_verified`: **`False`** (`0 / 6` approved provider licenses)
- `institutional_dataset_ready`: **`False`** (`SNAP-NSE-BSE-LICENSED-V2` blocked)
- `allow_live_execution`: **`False`**

---

## 2. Coverage Before vs. After Phase 16B Integration

| Coverage Metric | Before Phase 16B | After Phase 16B (`run_phase16b_acquisition.py`) | Change & Why |
| :--- | :--- | :--- | :--- |
| **Engineering Pipeline Capability** | Schema & evaluation ready (`P16A`) | Full 6-adapter vault, acquisition jobs, Celery & 15-tab UI | **Upgraded to `ENGINEERING_COMPLETE`** |
| **Active NSE Equities (DB Candles)** | `76.92%` (`10/13` benchmark) Yahoo | `76.92%` (`10/13` Yahoo) + `0` licensed | Unchanged (awaiting vendor credentials) |
| **Delisted / Transitioned Historical Bars** | `0.0%` (`0/13`) | `0.0%` (`0/13`; `12 LICENSE_BLOCKED`, `5 SURVIVORSHIP_BIASED`) | Unchanged (awaiting NSE Bhavcopy / CMIE / EODHD) |
| **PIT Historical Constituents** | `0.0%` (`0/26`) | `0.0%` (`0/26` `POINT_IN_TIME_VERIFIED`) | Unchanged (awaiting NSE Indices / BSE Indices) |
| **BSE `.BO` Equity Feed** | `0.0%` (`0/2`) | `0.0%` (`0/2`) | Unchanged (awaiting BSE Historical Bhavcopy) |
| **Research Integration Bridge** | Legacy Yahoo / `RawAdjustedBarStore` only | Provenance-aware `resolve_research_series_with_provenance` | Ready to feed `UnifiedMarketBar` once acquired |
