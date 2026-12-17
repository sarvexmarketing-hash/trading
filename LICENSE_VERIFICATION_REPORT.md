# LICENSE VERIFICATION REPORT (PHASE 16B)

**Table:** `provider_credential_vaults` (`license_approved`, `license_evidence_ref`, `license_approved_by`)  
**Endpoint:** `POST /api/v1/data-foundation/providers/{provider_id}/license/approve`

---

## 1. Licensing Enforcement Architecture

1. **Authentication != License Approval:** Passing `/verify` advances a vault only to `AUTHENTICATED` / `LICENSE_PENDING`. Calling `start_acquisition_job` while `license_approved = False` deterministically halts the job in status **`BLOCKED_UNLICENSED`**.
2. **Written Evidence Mandatory:** `/license/approve` validates `len(license_evidence_ref) >= 5`, requires configured credentials, logs an `AuditLog` entry (`PROVIDER_LICENSE_APPROVED`), and only enables `INGESTION_ENABLED` after `sample_validated = True`.

---

## 2. Live License Status (`0 / 6` Approved)

| Provider ID | Credentials Configured? | Documented License Approved? | Evidence Ref | Ingestion Eligible? |
| :--- | :---: | :---: | :--- | :---: |
| `nse_data_analytics` | NO | **NO** (`LICENSE_BLOCKED`) | None (`None`) | **NO** |
| `bse_india` | NO | **NO** (`LICENSE_BLOCKED`) | None (`None`) | **NO** |
| `zerodha_kite_connect` | NO | **NO** (`LICENSE_BLOCKED`) | None (`None`) | **NO** |
| `truedata` | NO | **NO** (`LICENSE_BLOCKED`) | None (`None`) | **NO** |
| `eodhd` | NO | **NO** (`LICENSE_BLOCKED`) | None (`None`) | **NO** |
| `cmie_prowessdx` | NO | **NO** (`LICENSE_BLOCKED`) | None (`None`) | **NO** |
