# MULTI-SOURCE RECONCILIATION REPORT (PHASE 15)

**Date:** 2026-12-15  
**Module:** [multi_source_reconciliation.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/multi_source_reconciliation.py)  
**Table:** `multi_source_reconciliation_records`  
**Endpoints:** `GET /api/v1/data-foundation/multi-source-reconciliation`, `POST /api/v1/data-foundation/multi-source-reconciliation/run`

---

## 1. Configurable Tolerance Policy (`MultiSourceToleranceConfig`)

| Check Dimension | Default Tolerance | Discrepancy Code | Policy When Breached |
| :--- | :---: | :--- | :--- |
| **OHLC Divergence** | `±0.5%` (`price_tol_pct = 0.005`) | `OHLC_DIFF` | Record both observations; `MANUAL_REVIEW_REQUIRED` (never auto-pick winner) |
| **Volume Divergence** | `±5.0%` (`volume_tol_pct = 0.05`) | `VOLUME_DIFF` | Record both volumes; `MANUAL_REVIEW_REQUIRED` |
| **Missing Session** | Exact date alignment | `MISSING_SESSION` | Record missing provider side; `SOURCE_UNAVAILABLE` or `MANUAL_REVIEW_REQUIRED` |
| **Corporate Action Jump** | `>15.0%` (`ca_jump_tol_pct = 0.15`) | `CA_DISCONTINUITY` | Flag discontinuity between dual feeds; `MANUAL_REVIEW_REQUIRED` |
| **Exchange Calendar Mismatch** | NSE/BSE trading holiday calendar | `CALENDAR_MISMATCH` | Flag holiday candle supply; `MANUAL_REVIEW_REQUIRED` |
| **Duplicate Session Records** | `(exchange, symbol, bar_date)` uniqueness | `DUPLICATE_RECORD` | Flag intra-batch duplicate; `MANUAL_REVIEW_REQUIRED` |
| **Adjustment Ratio Mismatch** | `>5.0%` (`adjustment_ratio_tol = 0.05`) | `SUSPICIOUS_ADJUSTMENT` | Compare `adj_close / close` divergence; `MANUAL_REVIEW_REQUIRED` |
| **Security Mapping Divergence** | `(symbol, isin)` consistency | `MAPPING_ERROR` | Compare canonical security identity; `MANUAL_REVIEW_REQUIRED` |

---

## 2. Database Reconciliation Run Results

- **Phase 15 Multi-Source DB Run (`MREC-16EDD42C06`):**
  - **Providers Compared:** `yahoo_finance_delayed` vs. `nse_cm_bhavcopy_official`
  - **Observation Summary:** `yahoo_finance_delayed` contains `44` active equities (`NIFTY 50` last close `25921.8` on `2026-12-11`), while `nse_cm_bhavcopy_official` contains `0` ingested bars (`UNCONFIGURED_REQUIRES_LICENSE`).
  - **Recorded Finding:** `1` `HIGH MISSING_SESSION` record (`reconciliation_decision = SOURCE_UNAVAILABLE`, `tolerance_breached = true`).
- **Updated Single-Source Data Quality Audit (`REC-85F512D392`):**
  - Total issues dropped from `22` (Phase 14 `REC-76F69FA94C`) to **`19`** (`LOW: 5`, `MEDIUM: 8`, `HIGH: 3`, `CRITICAL: 1`, `INFO: 2`), with **`SYMBOL_MAPPING_ERROR = 0`** following ISIN resolution for `YESBANK`, `ZEEL`, and `IDEA`.

**Verification Note:** Automated adversarial unit tests (`test_multi_source_reconciliation_all_discrepancies_and_rbac_api`) verify deterministic detection of `OHLC_DIFF`, `VOLUME_DIFF`, `MISSING_SESSION`, `CA_DISCONTINUITY`, `DUPLICATE_RECORD`, `CALENDAR_MISMATCH`, and `SUSPICIOUS_ADJUSTMENT` under strict non-auto-correction rules.
