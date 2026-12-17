# PHASE 17A BASELINE REPOSITORY & SERVICE AUDIT

**Audit Date:** `2026-12-17`  
**Repository:** `/Users/javedsayed/Downloads/trade`  
**Live Execution Flag:** `ALLOW_LIVE_EXECUTION=False`  
**Alembic Revision at Baseline:** `c004438bdc54 (head)` (`phase16b_multi_provider_acquisition`)

---

## 1. Existing Module Inventory Audited (Reused, Not Duplicated)

- **Provider Adapters (`provider_adapters_v2.py` & `licensed_adapters.py`):** Unified 15-method `BaseInstitutionalProvider` covering `nse_data_analytics`, `bse_india`, `zerodha_kite_connect`, `truedata`, `eodhd`, and `cmie_prowessdx`, plus `SlidingWindowRateLimiter`, SHA-256 payload hashing, and `redact_credentials`.
- **Credential Security (`credential_vault.py`):** Fernet encryption at rest (`ProviderCredentialVault`), masked previews, `12`-state tracking, zero plaintext API exposure. Missing in Phase 16B: explicit secret rotation / credential deletion endpoint & full 8-stage onboarding metadata + requirements checklist per provider.
- **Acquisition Engine & Workers (`acquisition_engine.py`, `celery_app.py`, `jobs.py`):** `ProviderOrchestrator`, `start_acquisition_job`, `execute_acquisition_job` (checkpointed symbol resumption & duplicate dedup), `cancel_acquisition_job`, `refresh_delisted_recovery_statuses`, and Redis/Celery task `run_institutional_acquisition_job` (`REDIS_PING: True`, broker `redis://localhost:6379/1`).
- **Evaluation, Samples & Coverage (`provider_comparison.py`, `procurement_registry.py`, `coverage_benchmark.py`, `sample_validation.py`, `delisted_recovery.py`, `institutional_bridge.py`):** Preserved intact for extension.
- **Gap Identified for Phase 17A Implementation:**
  1. Missing normalized `ProviderLicenseEvidence` model distinguishing document/contract upload (`PENDING_OWNER_APPROVAL`) from explicit owner license approval (`APPROVED`).
  2. Missing normalized `InstitutionalDatasetApproval` 15-state governance record (`NOT_CONFIGURED` -> `APPROVED_FOR_RESEARCH`) gating promotion to research engine without auto-approving.
  3. Missing unified `/api/v1/data-foundation/onboarding/*` & `/datasets/*` wizard routes + secret rotation/deletion + enhanced Kite OAuth URL/session diagnostics + 15-tab onboarding wizard UI.

---

## 2. Verified Database & Test Baseline (`2026-12-17`)

- **Backend Test Suite (`.venv/bin/pytest -q`):** `62 passed` (`15.34s`).
- **Preserved Phase 11–16B Entities:** `StrategyResearchRun = 88`, `ResearchExperimentManifest = 10`, `DatasetSnapshot = 1` (`SNAP-NSE-10Y-YAHOO-V1`, `SURVIVORSHIP_BIASED`), `SecurityMaster = 60` (`60/60` ISINs), `HistoricalCandle = 164,884` (`yahoo_finance_delayed`), `ProviderEvaluationRecord = 6`, `VendorProcurementRecord = 6`, `ProviderCoverageBenchmarkRun = 7`, `DelistedRecoveryRecord = 17`.
- **Unconnected External State at Baseline:** `6 / 6` `ProviderCredentialVault` entries at `MISSING_CREDENTIALS`, `license_approved = False`, `UnifiedMarketBar = 0`, `UnifiedCorporateFundamental = 0`, `SampleDataValidationRun = 0`, `DataAcquisitionJob = 0`.
- **Active Services Verified:** PostgreSQL `localhost:5433`, FastAPI `127.0.0.1:8001`, Next.js `127.0.0.1:3001`, Redis `localhost:6379` (`ping=True`).
