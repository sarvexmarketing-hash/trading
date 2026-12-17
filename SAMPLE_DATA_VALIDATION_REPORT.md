# SAMPLE DATA VALIDATION REPORT (PHASE 16A)

**Module:** [sample_validation.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/sample_validation.py) · Table: `sample_data_validation_runs`  
**Endpoints:** `GET /api/v1/data-foundation/sample-validation`, `POST /api/v1/data-foundation/sample-validation`

---

## 1. Epistemic Classification
- **Implemented:** 15-step immutable file archiving (`chmod 0o444`), SHA-256 verification, license/authorization check, documented schema gating (`NSE_BHAVCOPY`, `BSE_BHAVCOPY`, `EODHD_EOD_SAMPLE`, `KITE_TRUEDATA_OHLCV`, `CMIE_PROWESSDX_SAMPLE`), trading date & holiday checks, India ISIN format validation, exchange/symbol validation, OHLC ordering, non-negative volume, duplicate detection, missing-session gap detection, and `>25%` CA jump discontinuity detection.
- **Tested:** Adversarial tests (`test_sample_file_validation_schema_ohlc_isin_and_disclaimer`) verified `ACCEPTED_SAMPLE_ONLY`, `REJECTED_SCHEMA` (undocumented schema), and `REJECTED_INTEGRITY` (bad OHLC/ISIN/negative volume/duplicate).
- **Vendor-Confirmed / Real Samples Submitted:** **0 real vendor samples received or validated yet** (`total_samples = 0` in production PostgreSQL, awaiting vendor procurement).
- **Non-Extrapolation Guardrail:** Every passed sample carries `validation_status = ACCEPTED_SAMPLE_ONLY` and `sample_only_disclaimer = SAMPLE_VALIDATION_ONLY_NOT_FULL_ARCHIVE` — sample success NEVER claims full multi-year historical coverage.
