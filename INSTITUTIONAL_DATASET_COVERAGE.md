# INSTITUTIONAL DATASET COVERAGE REPORT

**Baseline Verification Date:** 2026-12-17  
**Target Snapshot (`V2`):** `SNAP-NSE-BSE-LICENSED-V2` -> **`BLOCKED_UNLICENSED` (2 / 12 mandatory gates passed)**  
**Preserved Baseline (`V1`):** `SNAP-NSE-10Y-YAHOO-V1` -> **`SURVIVORSHIP_BIASED` (`164,884` Yahoo candles)**

---

## Mandatory 12-Gate V2 Snapshot Audit

| Gate # | Gate ID | Status | Verified PostgreSQL Evidence / Gap |
| :---: | :--- | :---: | :--- |
| 1 | `PROVIDER_IDENTITY_VERIFIED` | `PASSED` | 6 institutional providers evaluated and mapped to env-backed adapters. |
| 2 | `APPROPRIATE_LICENSE_DOCUMENTED` | `BLOCKED` | `licensed_connected = 0` (`0` paid licences verified). |
| 3 | `AUTHORIZED_ACQUISITION_ESTABLISHED` | `BLOCKED` | No exchange/vendor procurement finalized or credentials supplied. |
| 4 | `REAL_DATA_SUCCESSFULLY_INGESTED` | `BLOCKED` | `licensed_raw_adjusted_bars = 0` (must exceed 0 from licensed source). |
| 5 | `SECURITY_MASTER_MAPPINGS_VERIFIED` | `PASSED` | `60 / 60` ISINs mapped (`YESBANK`, `ZEEL`, `IDEA` resolved). |
| 6 | `DELISTED_COVERAGE_EVALUATED` | `BLOCKED` | `12` delisted/merged/renamed entities still lack historical OHLCV; `5` active remain `SURVIVORSHIP_BIASED`. |
| 7 | `HISTORICAL_CONSTITUENT_COVERAGE_EVALUATED` | `BLOCKED` | `POINT_IN_TIME_VERIFIED` memberships = `0` (official NSE Indices / BSE constituent archives required). |
| 8 | `CORPORATE_ACTION_COVERAGE_VALIDATED` | `PARTIAL` | `12` curated actions tracked; `0` exchange-verified. |
| 9 | `MULTI_SOURCE_RECONCILIATION_COMPLETED` | `BLOCKED` | `multi_source_records = 1` (requires >= 2 active datasets to cross-check). |
| 10 | `RAW_ARCHIVE_CHECKSUMS_RECORDED` | `PARTIAL` | `verified_raw_archives = 1` (awaiting licensed OHLCV CSV/JSON drops). |
| 11 | `DATASET_SNAPSHOT_REPRODUCIBLE` | `BLOCKED` | `SNAP-NSE-BSE-LICENSED-V2` not minted; `SNAP-NSE-10Y-YAHOO-V1` remains preserved. |
| 12 | `RESEARCH_MANIFEST_INTEGRATION_VERIFIED` | `BLOCKED` | V2 manifests = `0` (`get_research_dataset_manifest_context` ready once `SNAP-NSE-BSE-LICENSED-V2` mints). |
