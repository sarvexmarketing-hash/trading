# PHASE 16 READINESS & DATA ACQUISITION NEXT STEPS

**Date:** 2026-12-15  
**Current Infrastructure State:** Phase 15 Complete (`272e2229fbf5 (head)`, `ALLOW_LIVE_EXECUTION=false`)  
**V1 Snapshot (Preserved):** `SNAP-NSE-10Y-YAHOO-V1` (`SURVIVORSHIP_BIASED`, `completeness_score = 0.7803`)  
**V2 Snapshot Status:** `SNAP-NSE-BSE-LICENSED-V2` -> **`BLOCKED_UNLICENSED`** (`4` unresolved blockers)

---

## 1. What Is Ready Today vs. What Remains Blocked

| Capability | Ready? | Empirical State |
| :--- | :---: | :--- |
| Phase 15 Licensed Provider Adapters (Auth, Pagination, Rate Limit, Backoff, Checksums, Audit Logs) | YES | Code complete & tested; waiting on `.env` credentials/drops |
| Permanent Security Master & `YESBANK`/`ZEEL`/`IDEA` ISIN Resolution | YES | `60 / 60` ISINs verified (`missing_isin = 0`, `SYMBOL_MAPPING_ERROR = 0`) |
| Multi-Source Reconciliation Engine (8 Discrepancy Checks, Non-Auto-Selecting) | YES | Code complete & DB-backed (`MREC-16EDD42C06`) |
| Delisted/Merged/Renamed Entity Audit & Anti-Survivor-Substitution Guard | YES | `17 / 17` priority ISINs tracked; `12` zero-bar series explicitly blocked |
| Official NSE/BSE Historical OHLCV & Dead-ISIN Bars | **NO** | `0` licensed bars ingested (`NO_LICENSED_NSE_BSE_BHAVCOPY_CONNECTED`) |
| Official Historical Index Constituents (`NIFTY 50`–`500`, `SENSEX`) | **NO** | `0` `POINT_IN_TIME_VERIFIED` memberships (`PIT_INDEX_CONSTITUENTS_UNLICENSED`) |
| BSE `.BO` Equity Feed & Pre-2023 SENSEX Coverage | **NO** | `BSE_EQUITY_FEED_UNINGESTED` |

---

## 2. Concrete Prerequisites Before Launching Phase 16 (First Genuine Licensed Re-Validation)

1. **Procure & Configure At Least One Authorized Historical Archive:**
   - Recommended minimum for daily survivorship-free research: **CMIE Prowessdx** (`CMIE_ARCHIVE_DIR`) OR **NSE Data & Analytics CM Bhavcopy** (`NSE_AUTHORIZED_DROP_DIR`) + **NSE Indices** historical constituent snapshots. Optionally pair **EODHD All-World (`EODHD_API_TOKEN`)** after verifying dead-ISIN completeness.
2. **Ingest & Reconcile Official Raw Archives:**
   - Deposit authorized files into raw vault (`raw_vault.py`, `chmod 0o444`), normalize into `raw_adjusted_ohlcv_bars`, and run `POST /api/v1/data-foundation/multi-source-reconciliation/run` to compare Yahoo vs. Official Bhavcopy.
3. **Mint Genuine `SNAP-NSE-BSE-LICENSED-V2` Snapshot & Re-Run Controlled Comparison:**
   - Only after all 4 `SnapshotAcquisitionBlocker` items resolve, create immutable `SNAP-NSE-BSE-LICENSED-V2`, attach it to fresh Phase 13 experiment manifests alongside `SNAP-NSE-10Y-YAHOO-V1`, and measure survivorship/adjustment/missing-data impact empirically before evaluating any strategy promotion gates.
