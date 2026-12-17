# LICENSED DATA ACQUISITION REPORT (PHASE 15)

**Date:** 2026-12-15  
**Target Snapshot:** `SNAP-NSE-BSE-LICENSED-V2`  
**Current Acquisition State:** **`BLOCKED_UNLICENSED`** (`4` unresolved `SnapshotAcquisitionBlocker` entries)  
**Baseline Snapshot Preserved:** `SNAP-NSE-10Y-YAHOO-V1` (`frozen_hash = 2b4c3f7a86883cdf...`, `SURVIVORSHIP_BIASED`, `completeness_score = 0.7803`)

---

## 1. Environment & Credential Audit

Before any ingestion attempt, [config.py](file:///Users/javedsayed/Downloads/trade/backend/app/core/config.py) and `.env` were audited. All provider secrets remain strictly env-injected (zero credentials hardcoded in source code):

| Provider ID | Expected Environment Variable(s) | Present in Env? | Licensing Status | Connection Status (`provider_onboarding_records`) |
| :--- | :--- | :---: | :--- | :--- |
| `nse_cm_bhavcopy_official` | `NSE_AUTHORIZED_DROP_DIR` | NO | `UNLICENSED_REQUIRES_SUBSCRIPTION` | `MISSING_CREDENTIALS` (`503 BLOCKED_MISSING_CREDS`) |
| `bse_eq_bhavcopy_official` | `BSE_AUTHORIZED_DROP_DIR` | NO | `UNLICENSED_REQUIRES_SUBSCRIPTION` | `MISSING_CREDENTIALS` (`503 BLOCKED_MISSING_CREDS`) |
| `zerodha_kite_connect` | `KITE_API_KEY`, `KITE_ACCESS_TOKEN` | NO | `UNLICENSED_REQUIRES_SUBSCRIPTION` | `MISSING_CREDENTIALS` (`503 BLOCKED_MISSING_CREDS`) |
| `truedata_market_api` | `TRUEDATA_API_USER`, `TRUEDATA_API_PASSWORD` | NO | `UNLICENSED_REQUIRES_SUBSCRIPTION` | `MISSING_CREDENTIALS` (`503 BLOCKED_MISSING_CREDS`) |
| `eodhd_india_delisted` | `EODHD_API_TOKEN` | NO | `UNLICENSED_REQUIRES_SUBSCRIPTION` | `MISSING_CREDENTIALS` (`503 BLOCKED_MISSING_CREDS`) |
| `cmie_prowessdx_archive` | `CMIE_ARCHIVE_DIR` | NO | `UNLICENSED_REQUIRES_SUBSCRIPTION` | `MISSING_CREDENTIALS` (`503 BLOCKED_MISSING_CREDS`) |
| `yahoo_finance_delayed` | *(Public Delayed Feed)* | N/A | `PUBLIC_NON_COMMERCIAL` (`license_verified=false`) | `CONNECTED` (`DELAYED_ONLY`) |

All `6` licensed adapter checks executed cleanly via `sync_provider_onboarding_status` in `run_phase15_acquisition.py` and persisted `6` explicit fail-closed audit rows (`response_status=503`, `error_code=BLOCKED_MISSING_CREDS`) in `provider_request_logs`. Zero unauthorized web scraping or authentication bypasses were attempted.

---

## 2. Official Exchange Onboarding Readiness (Workflow Ready, Ingestion Blocked)

The Phase 15 adapter layer in [licensed_adapters.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/licensed_adapters.py) implements full schema validation, SHA-256 checksum computation, sliding-window rate limiting (`60–180 rpm`), exponential backoff (`401`/`403` immediate abort, `429`/`5xx` retry), cursor pagination with cycle detection, and audit logging.

Once an operator places authorized CSV drops or API keys in `.env` and restarts the backend:
1. Raw official files are ingested into Phase 14's `raw_vault.py` (`chmod 0o444`, duplicate SHA-256 rejected).
2. Bars normalize into `raw_adjusted_ohlcv_bars` separately from `yahoo_finance_delayed`.
3. `POST /api/v1/data-foundation/multi-source-reconciliation/run` flags cross-source discrepancies (`MANUAL_REVIEW_REQUIRED`) without overwriting raw bars.

**Current Production Ingestion Status:** **BLOCKED** pending procurement of valid exchange/vendor credentials and drop directories.

---

## 3. Dataset Snapshot V2 Gate (`SNAP-NSE-BSE-LICENSED-V2`)

`evaluate_v2_snapshot_readiness` in [delisted_recovery.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/delisted_recovery.py) persisted **4 explicit blockers** in `snapshot_acquisition_blockers` rather than minting a synthetic V2 snapshot:

1. `NO_LICENSED_NSE_BSE_BHAVCOPY_CONNECTED` (`CRITICAL`): `0` licensed historical OHLCV sources configured.
2. `DELISTED_PRE_MERGER_OHLCV_MISSING` (`CRITICAL`): `11` delisted/merged/renamed/demerged entities + legacy `TATAMOTORS` series hold `0` historical OHLCV bars in Yahoo Finance.
3. `PIT_INDEX_CONSTITUENTS_UNLICENSED` (`HIGH`): Official quarterly addition/deletion membership archives from NSE Indices / BSE Indices not yet onboarded.
4. `BSE_EQUITY_FEED_UNINGESTED` (`HIGH`): Zero `.BO` BSE equity bars ingested; `SENSEX` index coverage spans only `2023-09-04..2026-12-11` (`804` bars).

Accordingly, **no Phase 13/14 comparison experiment against a V2 snapshot was executed**, because comparing `SNAP-NSE-10Y-YAHOO-V1` against a fabricated V2 snapshot would violate strict empirical honesty.
