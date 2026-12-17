# HISTORICAL ACQUISITION REPORT

**Verification Date:** 2026-12-17  
**Licensed Bars Acquired (`UnifiedMarketBar`):** `0`  
**Licensed Corporate Fundamentals (`UnifiedCorporateFundamental`):** `0`  
**Preserved Legacy Yahoo Bars (`HistoricalCandle`):** `164,884` (`SNAP-NSE-10Y-YAHOO-V1`, `SURVIVORSHIP_BIASED`)

---

## Acquisition Gate Status

All external provider historical acquisition pipelines remain **intentionally blocked (`BLOCKED_UNLICENSED`)** until:
1. Valid provider credentials or authorized exchange drop directories are supplied,
2. Stage 4 connection verification passes (`AUTH_ONLY_LICENSE_PENDING` -> connected), AND
3. Stage 5 explicit owner (`admin`) licence approval is recorded against formal licence evidence.

## Verified Acquisition Capabilities (Automated Test Proven)

- **Archive & API Ingestion**: `NseDataAnalyticsAdapter`, `BseIndiaAdapter`, `ZerodhaKiteAdapter`, `TrueDataAdapter`, `EodhdAdapter`, and `CmieProwessdxAdapter` wired through `ProviderOrchestrator` and `execute_acquisition_job`.
- **SHA-256 Raw Archival**: Every ingested chunk persists immutable bytes via `ingest_raw_bytes`.
- **Idempotency**: Re-running acquisition over identical `(provider_id, symbol, exchange, timeframe, bar_ts)` keys skips duplicates (`records_skipped_duplicate`) without overwriting bars.
- **Resumption**: Interrupted jobs store `checkpoint_state={"completed_symbols": ...}` and resume cleanly (`INTERRUPTED` -> `COMPLETED`).
- **Delisted Coverage Impact**: `refresh_delisted_recovery_statuses` keeps all `17` priority entities in `12 LICENSE_BLOCKED` + `5 SURVIVORSHIP_BIASED` until genuine licensed archives arrive.
