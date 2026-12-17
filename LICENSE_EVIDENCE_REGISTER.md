# LICENSE EVIDENCE REGISTER

**Database Table:** `provider_license_evidences` (`ProviderLicenseEvidence`)  
**Current Records in PostgreSQL:** `0`  
**Owner-Approved Licences:** `0 / 6`

---

## Institutional Governance Controls Implemented

1. **No Auto-Approval on Upload**: Uploading licence documentation (`POST /api/v1/data-foundation/onboarding/{provider_id}/license-evidence`, accessible to `admin` and `analyst`) creates a `ProviderLicenseEvidence` record locked to `review_status = "PENDING_OWNER_APPROVAL"`.
2. **Owner-Only (`admin`) Sign-Off**: `POST /api/v1/data-foundation/onboarding/{provider_id}/approve-license` enforces `require_role("admin")`. Analysts receive HTTP `403 Forbidden`; viewers receive HTTP `403 Forbidden`.
3. **Mandatory Licence Metadata Captured**:
   - `product_name`, `license_document_ref`, `effective_date`, `expiry_date`
   - `permitted_exchanges`, `permitted_datasets`
   - `historical_data_rights`, `internal_research_rights`, `commercial_use_rights`
   - `derived_data_rights`, `storage_retention_terms`, `redistribution_restrictions`, `seat_user_restrictions`
4. **Expiry Validation Gate**: Attempting to approve an evidence row whose `expiry_date` precedes the current UTC date rejects the approval (`HTTP 422`) and transitions the evidence row to `EXPIRED`.
5. **Known Pricing & Terms Baseline** (from persisted usage/comparison register):
   - `nse_data_analytics`, `bse_india`, `truedata`, `cmie_prowessdx`: `REQUIRES_VENDOR_CONFIRMATION` (commercial quote pending owner inquiry)
   - `eodhd`: Published base/all-world tiers (`$19.99`–`$99.99/mo` published summary; formal internal retention/exchange addendum subject to owner confirmation)
   - `zerodha_kite_connect`: Published Connect API plan (`INR 500/mo` updated summary / personal historical availability; redistribution prohibited)
