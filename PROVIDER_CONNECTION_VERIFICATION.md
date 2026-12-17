# PROVIDER CONNECTION VERIFICATION REPORT

**Verification Timestamp:** 2026-12-17  
**External Connections Verified:** `0 / 6`  
**Secret Exposure Check:** Verified zero plaintext secret emission in `ProviderCredentialVault`, API responses, or `AuditLog` entries.

---

## Live Connection Diagnostics

| Provider ID | Expected Env / Vault Keys | Vault State | Connected | Authenticated | Last Verified | Diagnostic Detail |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| `nse_data_analytics` | `NSE_AUTHORIZED_DROP_DIR` | `MISSING_CREDENTIALS` | `False` | `False` | `null` | Missing required credentials/drops: NSE_AUTHORIZED_DROP_DIR |
| `bse_india` | `BSE_AUTHORIZED_DROP_DIR` | `MISSING_CREDENTIALS` | `False` | `False` | `null` | Missing required credentials/drops: BSE_AUTHORIZED_DROP_DIR |
| `zerodha_kite_connect` | `KITE_API_KEY`, `KITE_ACCESS_TOKEN` | `MISSING_CREDENTIALS` | `False` | `False` | `null` | Missing required credentials/drops: KITE_API_KEY, KITE_ACCESS_TOKEN |
| `truedata` | `TRUEDATA_API_USER`, `TRUEDATA_API_PASSWORD` | `MISSING_CREDENTIALS` | `False` | `False` | `null` | Missing required credentials/drops: TRUEDATA_API_USER, TRUEDATA_API_PASSWORD |
| `eodhd` | `EODHD_API_TOKEN` | `MISSING_CREDENTIALS` | `False` | `False` | `null` | Missing required credentials/drops: EODHD_API_TOKEN |
| `cmie_prowessdx` | `CMIE_ARCHIVE_DIR` | `MISSING_CREDENTIALS` | `False` | `False` | `null` | Missing required credentials/drops: CMIE_ARCHIVE_DIR |

## Verified Engine Safeguards (Tested via Unit Suite)

- **Token Expiry Enforcement**: `verify_provider_connection_stage4` compares `ProviderCredentialVault.token_expires_at` (timezone-normalized across PostgreSQL & SQLite) against UTC now and fail-closes expired tokens to `AUTHENTICATION_FAILED` + records `PROVIDER_TOKEN_EXPIRED` in `AuditLog`.
- **Auth vs. Licence Separation**: Valid credentials or drop directories produce `AUTH_ONLY_LICENSE_PENDING` (`license_verified=False`) and still block full backfill (`BLOCKED_UNLICENSED`) until explicit owner licence approval is recorded.
- **Rotation & Deletion**: `configure_provider_credentials(..., rotate=True)` replaces secret sets cleanly and resets `last_verified_at`; `DELETE /api/v1/data-foundation/onboarding/{provider_id}/credentials` wipes `encrypted_payload` and resets vault state to `MISSING_CREDENTIALS`.
