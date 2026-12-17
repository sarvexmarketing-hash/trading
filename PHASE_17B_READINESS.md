# PHASE 17B READINESS ASSESSMENT

**Phase 17A Engineering Status:** Complete (`67/67` backend pytest passing, `18/18` Next.js production routes built, PostgreSQL `e698271dab8b (head)`, live `:8001` and `:3001` healthy, `ALLOW_LIVE_EXECUTION = False`).  
**Phase 17A Operational Data Acquisition Status:** **BLOCKED ON COMMERCIAL PROCUREMENT & CREDENTIALS**.

---

## Remaining Unresolved Blockers Before Phase 17B Research Re-Validation

1. **Zero Licensed Provider Subscriptions Active**: Owner budget decision, contract execution, and written licence upload + owner (`admin`) approval are required for at least an official EOD + corporate history stack (recommended: NSE Data & Analytics + NSE Indices + BSE India + CMIE Prowessdx, or budget-constrained EODHD + Kite starter with explicit survivorship disclosure).
2. **Dead-ISIN & Historical Constituent Deficit**: `12` priority delisted/merged companies have `0` historical OHLCV bars and `0` `POINT_IN_TIME_VERIFIED` index constituent intervals exist. Phase 17B must **NOT** re-run survivorship-free strategy validation until `DS-NSE-CM-BHAVCOPY-V2` (and companion CMIE/BSE datasets) reach `APPROVED_FOR_RESEARCH` and `SNAP-NSE-BSE-LICENSED-V2` passes all `12 / 12` gates.
3. **Production Deployment Security**: Before deploying beyond `127.0.0.1`, configure strong non-default `SECRET_KEY`, HTTPS/TLS termination, and automated PostgreSQL/raw-archive backups.

## Ready-to-Execute Owner Sequence in Phase 17A UI (`/quant` -> Data Foundation)

1. Select provider (`Provider Selection`) and review exact requirements (`Requirements Checklist`).
2. Enter valid API keys / archive drop directory (`Credential Config`) -> click `Verify Connection`.
3. Upload signed commercial/research licence details (`Licence Verification`) -> Owner (`admin`) clicks `Approve Licence`.
4. Submit authorized vendor CSV/JSON sample (`Sample Upload & Validation`) -> verify `ACCEPTED_SAMPLE_ONLY`.
5. Launch backfill (`Historical Backfill` / `Acquisition Jobs`), review coverage (`Historical Coverage` / `Delisted Coverage` / `Multi-Source Recon`), and promote (`Dataset Approval`).
