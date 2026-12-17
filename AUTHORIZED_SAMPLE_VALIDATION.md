# AUTHORIZED SAMPLE VALIDATION REPORT

**Database Table:** `sample_data_validation_runs` (`SampleDataValidationRun`)  
**Current Sample Runs in PostgreSQL:** `0` (No unauthorized/fabricated vendor samples submitted)  
**Documented Schemas:** `NSE_BHAVCOPY`, `BSE_BHAVCOPY`, `EODHD_EOD_SAMPLE`, `KITE_TRUEDATA_OHLCV`, `CMIE_PROWESSDX_SAMPLE`

---

## Validation Workflow Implemented

1. **Mandatory Sample Authorization Reference**: Every sample submission requires `license_or_sample_authorization` alongside raw CSV/JSON payload (`POST /api/v1/data-foundation/onboarding/{provider_id}/validate-sample`).
2. **Immutable Raw Archival**: Raw bytes are stored read-only (`chmod 0444`) under `raw_vault` with SHA-256 verification before parsing.
3. **15-Check Structural & OHLCV Validation**:
   - File format & required column check (`symbol`, `open`, `high`, `low`, `close`, date column) -> invalid headers fail explicitly with `REJECTED_SCHEMA`.
   - Price positivity, High >= max(Open, Close), Low <= min(Open, Close), non-negative Volume, ISIN regex (`^IN[A-Z0-9]{10}$`), duplicate `(symbol, bar_date)` checks, and NSE market holiday verification.
4. **Strict Research Scope Disclaimer**: Passing samples achieve `ACCEPTED_SAMPLE_ONLY` and never overwrite historical `SNAP-NSE-10Y-YAHOO-V1` candles or unlock production `APPROVED_FOR_RESEARCH` status.

## Deterministic Test Verification

In `tests/test_phase17a_onboarding_approval.py`:
- Malformed headers (`SYMBOL,FOO`) verified -> `REJECTED_SCHEMA` (`HTTP 200`, rejected safely).
- Valid normalized `NSE_BHAVCOPY` CSV verified -> `ACCEPTED_SAMPLE_ONLY` with SHA-256 digest and row counts persisted cleanly.
