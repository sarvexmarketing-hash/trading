# PROVIDER ONBOARDING STATUS REPORT (PHASE 17A)

**Verification Date:** 2026-12-17  
**Total Providers Integrated:** 6  
**External Providers Connected:** 0  
**Approved Licences:** 0

---

## 8-Stage Onboarding Matrix

| Provider ID | Category | Current Vault State | Stage 1 (Select) | Stage 2 (Reqs) | Stage 3 (Config) | Stage 4 (Verify) | Stage 5 (Licence) | Stage 6 (Sample) | Stage 7 (Backfill) | Stage 8 (Approval) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `nse_data_analytics` | `EXCHANGE_ARCHIVE` | `MISSING_CREDENTIALS` | DONE | DONE | PENDING | PENDING | PENDING | PENDING | BLOCKED | PENDING |
| `bse_india` | `EXCHANGE_ARCHIVE` | `MISSING_CREDENTIALS` | DONE | DONE | PENDING | PENDING | PENDING | PENDING | BLOCKED | PENDING |
| `zerodha_kite_connect` | `BROKER_API` | `MISSING_CREDENTIALS` | DONE | DONE | PENDING | PENDING | PENDING | PENDING | BLOCKED | PENDING |
| `truedata` | `INSTITUTIONAL_VENDOR` | `MISSING_CREDENTIALS` | DONE | DONE | PENDING | PENDING | PENDING | PENDING | BLOCKED | PENDING |
| `eodhd` | `GLOBAL_VENDOR` | `MISSING_CREDENTIALS` | DONE | DONE | PENDING | PENDING | PENDING | PENDING | BLOCKED | PENDING |
| `cmie_prowessdx` | `INSTITUTIONAL_VENDOR` | `MISSING_CREDENTIALS` | DONE | DONE | PENDING | PENDING | PENDING | PENDING | BLOCKED | PENDING |

## Provider-Specific Integration Details

- **NSE Data & Analytics**: `https://www.nseindia.com/products-services/data-and-info-vending-nse-data-analytics` — requires authorized `NSE_AUTHORIZED_DROP_DIR` historical archive delivery; NSE Indices historical constituent rights remain evaluated as a separate licence product.
- **BSE India**: `https://www.bseindia.com` — requires independent `BSE_AUTHORIZED_DROP_DIR` archive delivery; maintains strict licence separation from NSE.
- **Zerodha Kite Connect**: `https://kite.trade/docs/connect/v3/` — requires `KITE_API_KEY` + OAuth login session generating daily `KITE_ACCESS_TOKEN`; `build_kite_oauth_login_url` constructs `https://kite.trade/connect/login?v=3&api_key=...`. Active equities only; does not supply dead ISINs or PIT constituents.
- **TrueData**: `https://www.truedata.in/` — requires commercial API account (`TRUEDATA_API_USER`, `TRUEDATA_API_PASSWORD`). Strictly separates Desktop Velocity credentials from commercial API rights.
- **EODHD**: `https://eodhd.com/` — requires `EODHD_API_TOKEN`; supports NSE/BSE EOD (`~6–7Y` documented depth) and active/delisted probes (`delisted=1`) once licensed.
- **CMIE Prowessdx**: `https://prowessdx.cmie.com/` — batch file/archive drop workflow via `CMIE_ARCHIVE_DIR` (no invented REST API). Covers corporate fundamentals, financial statements, and historical corporate transitions once subscribed.
