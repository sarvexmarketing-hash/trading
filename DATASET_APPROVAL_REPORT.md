# DATASET APPROVAL REPORT (15-STATE GOVERNANCE LIFECYCLE)

**Database Table:** `institutional_dataset_approvals` (`InstitutionalDatasetApproval`)  
**PostgreSQL Seeded Datasets:** `7`  
**Approved for Research (`APPROVED_FOR_RESEARCH`):** `0 / 7`

---

## 15-State Lifecycle Model

`NOT_CONFIGURED` -> `CONFIGURED` -> `AUTHENTICATION_PENDING` -> `AUTHENTICATED` -> `LICENSE_PENDING` -> `LICENSE_VERIFIED` -> `SAMPLE_PENDING` -> `SAMPLE_VALIDATED` -> `ACQUISITION_PENDING` -> `ACQUISITION_RUNNING` -> `ACQUISITION_COMPLETED` -> `QUALITY_REVIEW` -> `APPROVED_FOR_RESEARCH` (terminal failure/halt states: `REJECTED`, `SUSPENDED`)

## Current PostgreSQL Dataset States

| Dataset ID | Provider | Snapshot Ref | Current State | PIT Score | Blockers Summary |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `DS-YAHOO-NSE-10Y-V1` | `yahoo_finance_delayed` | `SNAP-NSE-10Y-YAHOO-V1` | `QUALITY_REVIEW` | `0.7803` | `PUBLIC_NON_COMMERCIAL`; `SURVIVORSHIP_BIASED` (0 dead ISINs, 0 PIT index intervals). Permanently blocked from `APPROVED_FOR_RESEARCH`. |
| `DS-NSE-CM-BHAVCOPY-V2` | `nse_data_analytics` | `SNAP-NSE-BSE-LICENSED-V2` | `NOT_CONFIGURED` | `0.0000` | Credentials missing, handshake unverified, licence unapproved, sample missing, 0 bars, `INCOMPLETE_PIT_COVERAGE (< 0.75)`. |
| `DS-BSE-EQ-BHAVCOPY-V2` | `bse_india` | `SNAP-NSE-BSE-LICENSED-V2` | `NOT_CONFIGURED` | `0.0000` | Credentials missing, handshake unverified, licence unapproved, sample missing, 0 bars, `INCOMPLETE_PIT_COVERAGE (< 0.75)`. |
| `DS-CMIE-PROWESSDX-V2` | `cmie_prowessdx` | `SNAP-NSE-BSE-LICENSED-V2` | `NOT_CONFIGURED` | `0.0000` | Credentials missing, handshake unverified, licence unapproved, sample missing, 0 fundamentals, `INCOMPLETE_PIT_COVERAGE (< 0.75)`. |
| `DS-EODHD-DELISTED-V2` | `eodhd` | `null` | `NOT_CONFIGURED` | `0.0000` | Credentials missing, handshake unverified, licence unapproved, sample missing, 0 bars, `INCOMPLETE_PIT_COVERAGE (< 0.75)`. |
| `DS-KITE-INTRADAY-V2` | `zerodha_kite_connect` | `null` | `NOT_CONFIGURED` | `0.0000` | Credentials missing, handshake unverified, licence unapproved, sample missing, 0 intraday bars. |
| `DS-TRUEDATA-INTRADAY-V2` | `truedata` | `null` | `NOT_CONFIGURED` | `0.0000` | Credentials missing, handshake unverified, licence unapproved, sample missing, 0 intraday bars. |

## Promotion Gate Enforcement Verification

- `POST /api/v1/data-foundation/datasets/DS-YAHOO-NSE-10Y-V1/approve` (`decision="APPROVED_FOR_RESEARCH"`) -> Rejected (`HTTP 422`).
- `POST /api/v1/data-foundation/datasets/DS-NSE-CM-BHAVCOPY-V2/approve` -> Blocked (`HTTP 403` for `analyst`; `HTTP 422` for `admin` while any quality or PIT gate fails).
- `get_research_dataset_manifest_context(db, dataset_id)` exposes governance metadata (`approved_for_research`, `licence_classification`, `pit_completeness`, `blockers`, `snapshot_classification`) directly to Phase 13/17 experiment manifests.
