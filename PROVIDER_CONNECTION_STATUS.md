# PROVIDER CONNECTION STATUS REPORT (PHASE 16B)

**Table:** `provider_credential_vaults` · **Module:** [credential_vault.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/credential_vault.py)  
**Endpoints:** `GET /api/v1/data-foundation/providers`, `GET /api/v1/data-foundation/providers/health`, `POST /api/v1/data-foundation/providers/{provider_id}/verify`

---

## 1. Live Production Connection State (`run_phase16b_acquisition.py`)

> [!IMPORTANT]
> **Zero providers genuinely connected to live paid APIs or official exchange drops (`0 / 6` live).** Mock transport tests in pytest do NOT count as live vendor connectivity.

| Provider ID | Genuinely Connected? | Current 12-State Lifecycle | Missing Environment Credentials / Drops | Secrets Exposed in GET APIs? |
| :--- | :---: | :--- | :--- | :---: |
| `nse_data_analytics` | **NO** | `MISSING_CREDENTIALS` | `NSE_AUTHORIZED_DROP_DIR` | NO (Fernet encrypted + masked) |
| `bse_india` | **NO** | `MISSING_CREDENTIALS` | `BSE_AUTHORIZED_DROP_DIR` | NO (Fernet encrypted + masked) |
| `zerodha_kite_connect` | **NO** | `MISSING_CREDENTIALS` | `KITE_API_KEY`, `KITE_ACCESS_TOKEN` | NO (Fernet encrypted + masked) |
| `truedata` | **NO** | `MISSING_CREDENTIALS` | `TRUEDATA_API_USER`, `TRUEDATA_API_PASSWORD` | NO (Fernet encrypted + masked) |
| `eodhd` | **NO** | `MISSING_CREDENTIALS` | `EODHD_API_TOKEN` | NO (Fernet encrypted + masked) |
| `cmie_prowessdx` | **NO** | `MISSING_CREDENTIALS` | `CMIE_ARCHIVE_DIR` | NO (Fernet encrypted + masked) |

**Active Public Research Baseline Only:** `yahoo_finance_delayed` remains active (`PUBLIC_NON_COMMERCIAL`, `164,884` candles in `historical_candles`) and is never mislabeled as a connected licensed provider.
