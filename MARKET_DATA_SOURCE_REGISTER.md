# MARKET DATA SOURCE REGISTER & LICENSING AUDIT (PHASE 14)

**Table:** `market_data_sources` & `raw_data_archives`  
**Endpoint:** `GET /api/v1/data-foundation/sources`, `GET /api/v1/data-foundation/archives`

---

## 1. Registered Sources & Exact Licensing Status

| Source ID | Source Name | Type | Licensing Status | Official Exchange? | Redistribution Allowed? | Coverage Window | Current Ingestion Status |
| :--- | :--- | :--- | :--- | :---: | :---: | :--- | :--- |
| `yahoo_finance_delayed` | Yahoo Finance Public Delayed OHLCV Feed (`.NS` / `^NSEI` / `^CRSLDX`) | `PUBLIC_DELAYED_FEED` | `PUBLIC_DELAYED_NON_COMMERCIAL` | **NO** | **NO** | `2016-12-19..2026-12-11` (`130,369` 1d bars across `44` eq + `10` idx) | `DELAYED_ONLY` |
| `nse_cm_bhavcopy_official` | NSE Cash Market Official Historical Bhavcopy (UDiFF / Legacy CM) | `NSE_BHAVCOPY` | `UNCONFIGURED_REQUIRES_LICENSE` | YES | NO | `None` (requires authorized CSV drops) | `UNCONFIGURED` |
| `bse_eq_bhavcopy_official` | BSE Equity Official Historical Bhavcopy | `BSE_BHAVCOPY` | `UNCONFIGURED_REQUIRES_LICENSE` | YES | NO | `None` (requires licensed BSE files) | `UNCONFIGURED` |
| `nse_indices_pit_constituents` | NSE Indices / Asia Index Historical Constituent Snapshots | `INDEX_CONSTITUENTS` | `UNCONFIGURED_REQUIRES_LICENSE` | YES | NO | `None` (requires NSE Indices license) | `UNCONFIGURED` |
| `nse_bse_corporate_actions` | NSE/BSE Official Corporate Actions Registry | `CORPORATE_ACTIONS` | `LOCAL_ARCHIVE_UNVERIFIED` | YES (schema) | NO | Curated `12` NSE corporate events | `ACTIVE` (curated local ledger) |
| `nsdl_cdsl_exchange_security_master` | NSE/BSE & NSDL/CDSL ISIN Security Master Registry | `SECURITY_MASTER` | `LOCAL_ARCHIVE_UNVERIFIED` | YES (schema) | NO | `60` tracked entities (`57` ISINs) | `ACTIVE` (raw vaulted `SHA-256`) |
| `nse_bse_delisted_securities` | NSE/BSE Delisted, IBC-Extinguished & Suspended Securities Archive | `DELISTED_REGISTRY` | `LOCAL_ARCHIVE_UNVERIFIED` | YES (schema) | NO | Delisted metadata tracked; OHLCV absent | `ACTIVE` (audit markers only) |

---

## 2. Immutable Raw Vault Audit

- **Storage Mechanism:** `raw_vault.py` computes SHA-256 over incoming payload bytes, checks `raw_data_archives` for duplicate digests (`DUPLICATE_REJECTED`), validates UTF-8 integrity (`CORRUPTED`) and required column schema (`SCHEMA_MISMATCH`), writes verified raw bytes unmodified to disk, sets POSIX **`chmod 0o444`** (read-only), and supports `verify_raw_archive_checksum` verification prior to reprocessing.
- **Persisted Production Archive:** `security_master_nse_bse_audit.csv` (`source_id=nsdl_cdsl_exchange_security_master`, SHA-256 prefix `8fea77fcbea2f7f8`, `ingestion_status=VERIFIED`, `checksum_match=True`).
- **Licensing Enforcement:** AegisQuant explicitly rejects labeling `yahoo_finance_delayed` as official exchange data and prohibits commercial redistribution of unverified public scrapes.
