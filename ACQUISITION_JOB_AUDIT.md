# ACQUISITION JOB AUDIT REPORT

**Database Table:** `data_acquisition_jobs` (`DataAcquisitionJob`)  
**PostgreSQL Live Job Count:** `0`  
**PostgreSQL Provider Request Usage:** `0` requests across all 6 providers

---

## Lifecycle & Resiliency Controls Tested

| Capability | Endpoint / Service | Verified Test Outcome |
| :--- | :--- | :--- |
| **Unlicensed Rejection** | `POST /api/v1/data-foundation/onboarding/{id}/acquire` | Returns job status `BLOCKED_UNLICENSED` with `0` bars inserted when `license_approved=False`. |
| **Symbol Checkpoint Interrupt & Resume** | `execute_acquisition_job(..., interrupt_after_symbols=1)` & `POST /acquisition/jobs/{job_id}/resume` | Transitions `QUEUED` -> `INTERRUPTED` recording `checkpoint_state["completed_symbols"]`; resume completes remaining symbols with duplicate protection. |
| **Job Cancellation** | `POST /api/v1/data-foundation/acquisition/jobs/{job_id}/cancel` | Transitions `QUEUED` job cleanly to `CANCELLED` (`HTTP 200`, analyst/admin only). |
| **Background Celery Dispatch** | `dispatch_acquisition_background` | Redis broker (`redis://localhost:6379/1`) verified reachable (`REDIS_PING: True`); executes asynchronously when `run_in_background=True`. |
| **API Usage & Rate-Limit Ledger** | `ProviderUsageCostLedger` | Tracks `requests_consumed`, `failed_requests`, `rate_limit_hits`, and `records_acquired` per provider (all currently `0` in PostgreSQL). |
