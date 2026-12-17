# PHASE 17 READINESS & RECOMMENDED EXECUTION STEPS

**Date:** `2026-12-16`  
**Phase 16B Engineering State:** **`ENGINEERING_COMPLETE`**  
**Phase 16B Acquisition / Licensing / Dataset Readiness:** **`BLOCKED_AWAITING_CREDENTIALS_AND_LICENSES`** (`ALLOW_LIVE_EXECUTION=False`)

---

## 1. Exact Remaining Blockers Before Phase 17 (Point-in-Time Alpha Re-Validation)

1. **`NO_CREDENTIALS_CONFIGURED` (`6 / 6` providers in `MISSING_CREDENTIALS`)**: Owner has not yet entered API keys, tokens, or authorized exchange CSV directories (`NSE_AUTHORIZED_DROP_DIR`, `BSE_AUTHORIZED_DROP_DIR`, `CMIE_ARCHIVE_DIR`, `KITE_*`, `TRUEDATA_*`, `EODHD_API_TOKEN`).
2. **`NO_LICENSE_EVIDENCE_APPROVED` (`0 / 6` approved)**: Written subscription contracts / invoices have not been recorded via `/api/v1/data-foundation/providers/{id}/license/approve`.
3. **`ZERO_SAMPLES_VALIDATED_IN_PROD`**: `0` vendor sample payloads submitted via `/providers/{id}/test-sample`.
4. **`SNAP-NSE-BSE-LICENSED-V2` (`BLOCKED_UNLICENSED`, `2 / 12` gates)**: Cannot mint V2 until real dead-ISIN bars, BSE equities, and PIT index constituent intervals are ingested and multi-source reconciled.

---

## 2. Exact Next Steps for Owner & Phase 17

1. **Select & Procure Chosen Data Stack:** Reference [PHASE_16B_READINESS.md](file:///Users/javedsayed/Downloads/trade/PHASE_16B_READINESS.md) — **Option B (`NSE Data & Analytics / NSE Indices` + `CMIE Prowessdx` + optional `Zerodha Kite Connect`)** or **Option A (`EODHD` + `Kite Connect`)** for initial exploratory testing.
2. **Enter Encrypted Credentials in Quant Lab UI (`3. API Credentials`) or `.env`**, then click **Run Handshake (`2. Connections`)** to confirm real provider auth.
3. **Upload & Validate Real Sample Files (`13. Data Quality & Samples`)**, confirm ISIN/OHLC/schema passes cleanly, then record written license ref in **`4. License Verification`**.
4. **Execute Historical Backfill & Delisted Recovery (`8. Historical Backfill` & `7. Acquisition Jobs`)** across active, delisted/merged (`17` priority entities), corporate actions, and PIT constituent datasets; run **`12. Multi-Source Recon`** comparing Yahoo vs Official Bhavcopy.
5. **Only After All `12 / 12` V2 Gates Pass -> Mint `SNAP-NSE-BSE-LICENSED-V2` and Launch Phase 17:** Re-run Phase 11–13 strategies deterministically against the unbiased `SNAP-NSE-BSE-LICENSED-V2` universe before making any paper-trading promotion decisions.
