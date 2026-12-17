# ADAPTER VALIDATION & HARDENING REPORT (PHASE 16A)

**Module:** [licensed_adapters.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/licensed_adapters.py)  
**Endpoint:** `GET /api/v1/data-foundation/providers/capabilities`, `POST /api/v1/data-foundation/providers/{provider_id}/verify-connection`

---

## 1. Epistemic Classification
- **Implemented:** Hardened `LicensedProviderAdapter` supporting explicit 8-state lifecycle (`NOT_CONFIGURED`, `MISSING_CREDENTIALS`, `AUTHENTICATION_FAILED`, `LICENSE_UNVERIFIED`, `CONNECTION_VERIFIED`, `SAMPLE_VALIDATED`, `INGESTION_APPROVED`, `INGESTION_BLOCKED`), `redact_credentials` regex + env-secret scrubber across logs and error messages, `get_capability_profile()`, SHA-256 checksum computation, sliding-window RPM limiting, exponential backoff (`401`/`403`/`422`/`503` abort immediately), and duplicate pagination cursor loop rejection.
- **Tested & Independently Verified:** Automated tests verify secret redaction in `ProviderRequestLog`, duplicate cursor loop abort, 401/503 fail-closed behavior, and HTTP `200` != license verification (`http_ok_proves_license = False`).
- **Awaiting Procurement:** Real API/SFTP handshakes remain `MISSING_CREDENTIALS` across all 6 adapters (`0` licensed credentials in `.env`).

---

## 2. Hardened Adapter Capabilities Snapshot

| Adapter ID | Current Adapter State | Supported Exchanges | Rate Limit | Checksum / Schema | License Verified? |
| :--- | :--- | :--- | :---: | :--- | :---: |
| `nse_cm_bhavcopy_official` | `MISSING_CREDENTIALS` | `NSE` | `120 rpm` | `SHA-256` / Enforced | NO |
| `bse_eq_bhavcopy_official` | `MISSING_CREDENTIALS` | `BSE` | `120 rpm` | `SHA-256` / Enforced | NO |
| `zerodha_kite_connect` | `MISSING_CREDENTIALS` | `NSE`, `BSE` | `180 rpm` (`3/s` hist) | `SHA-256` / Enforced | NO |
| `truedata_market_api` | `MISSING_CREDENTIALS` | `NSE`, `BSE` | `60 rpm` (min/tick tiered) | `SHA-256` / Enforced | NO |
| `eodhd_india_delisted` | `MISSING_CREDENTIALS` | `NSE`, `BSE` | `120 rpm` | `SHA-256` / Enforced | NO |
| `cmie_prowessdx_archive` | `MISSING_CREDENTIALS` | `NSE`, `BSE` | `60 rpm` | `SHA-256` / Enforced | NO |
