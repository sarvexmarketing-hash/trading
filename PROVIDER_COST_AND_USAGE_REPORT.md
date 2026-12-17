# PROVIDER COST AND USAGE REPORT (PHASE 16B)

**Table:** `provider_usage_cost_ledgers` · **Module:** [acquisition_engine.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/acquisition_engine.py)  
**UI Section:** `14. Usage, Costs & Quotes` inside Data Foundation

---

## 1. Request Consumption & Documented Monthly Fee Ledger (`run_phase16b_acquisition.py`)

| Provider ID | Requests Consumed | Failed / Rate-Limited | Records Acquired | Known Published Monthly Cost | Pricing Status |
| :--- | ---: | ---: | ---: | :--- | :--- |
| `zerodha_kite_connect` | `0` | `0 / 0` | `0` | `INR 500.0 / mo` *(Connect Plan)* | `PUBLISHED_CONNECT_PLAN` |
| `eodhd` | `0` | `0 / 0` | `0` | `USD 19.99 / mo` *(base; up to `$99.99/mo`)* | `PUBLISHED_BASE_PLAN_TIERED_TO_99_99` |
| `nse_data_analytics` | `0` | `0 / 0` | `0` | `UNKNOWN` | `REQUIRES_VENDOR_CONFIRMATION` |
| `bse_india` | `0` | `0 / 0` | `0` | `UNKNOWN` | `REQUIRES_VENDOR_CONFIRMATION` |
| `truedata` | `0` | `0 / 0` | `0` | `UNKNOWN` *(Velocity desktop excluded)* | `REQUIRES_VENDOR_CONFIRMATION` |
| `cmie_prowessdx` | `0` | `0 / 0` | `0` | `UNKNOWN` | `REQUIRES_VENDOR_CONFIRMATION` |

**Cost Safety Verified:** Zero paid API subscriptions were activated, zero charges incurred, and `100%` of vendor quote cells with unverified fees remain honestly marked `UNKNOWN` / `REQUIRES_VENDOR_CONFIRMATION`.
