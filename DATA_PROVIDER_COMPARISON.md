# DATA PROVIDER COMPARISON (PHASE 16A)

**Verification Date:** `2026-12-16`  
**Module:** [provider_comparison.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/provider_comparison.py) · Endpoint: `GET /api/v1/data-foundation/providers/comparison`  
**Honesty Rule:** Zero fabricated prices or coverage claims. Distinguishes **`OFFICIALLY_DOCUMENTED`**, **`VENDOR_CLAIMED`**, **`INDEPENDENTLY_TESTED`**, **`UNVERIFIED`**, and **`UNKNOWN`**.

---

## 1. Epistemic Boundaries
- **Implemented:** Deterministic `ProviderEvaluationRecord` comparison matrix for 6 independent providers (`nse_data_analytics`, `bse_india`, `zerodha_kite_connect`, `truedata`, `cmie_prowessdx`, `eodhd`).
- **Tested:** Verified evaluation invariant assertions preventing EODHD from claiming official exchange status or UNKNOWN items downgrading into false VERIFIED flags.
- **Independently Verified:** Local adapter tests + documentation URL checks (`nseindia.com`, `niftyindices.com`, `bseindia.com`, `kite.trade/docs/connect/v3/historical/`, `truedata.in`, `prowessdx.cmie.com`, `eodhd.com`).
- **Vendor-Confirmed:** **NONE.**
- **Unverified / Blocked / Awaiting Procurement:** Direct institutional archive pricing for NSE Data, NSE Indices, BSE, TrueData commercial APIs, and CMIE Prowessdx; Indian delisted coverage quality on EODHD.

---

## 2. Full Candidate Comparison Table

| Dimension | NSE Data & Analytics / NSE Indices | BSE India / Asia Index | Zerodha Kite Connect | TrueData | CMIE Prowessdx | EOD Historical Data (EODHD) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Classification / Role** | Official Primary Exchange (`NSE`) | Official Primary Exchange (`BSE`) | Active Broker API (`NSE`/`BSE`) | Authorized Intraday Vendor (`NSE`/`BSE`) | Supplementary Corporate, Fundamental & Dead-Company DB | Third-Party Global API (**NOT** official exchange) |
| **NSE Equity EOD** | `VERIFIED` | `NOT_SUPPORTED` | `VERIFIED` (active only) | `VERIFIED` (`10+y` EOD) | `VERIFIED` (`1989/1990+`) | `VENDOR_CLAIMED` (`.NSE`) |
| **BSE Equity EOD** | `NOT_SUPPORTED` | `VERIFIED` | `VERIFIED` (active only) | `VERIFIED` | `VERIFIED` (`1989/1990+`) | `VENDOR_CLAIMED` (`.BSE`) |
| **Intraday Bars** | `VENDOR_CLAIMED` (order/trade & TBT) | `VENDOR_CLAIMED` | `VERIFIED` (`1m`–`1h` chunked) | `VERIFIED` (`5d` tick, `6m` min std) | `NOT_SUPPORTED` | `VERIFIED` (post-2021 paid tiers) |
| **Delisted Coverage** | `VERIFIED` (via historical Bhavcopy) | `VERIFIED` (via historical Bhavcopy) | `NOT_SUPPORTED` (active master only) | `REQUIRES_VENDOR_CONFIRMATION` | `VERIFIED` (explicitly survivorship-free) | `VENDOR_CLAIMED` (`delisted=1`, ~6–7y non-US depth) |
| **Historical Index Constituents** | `VERIFIED` (separate NSE Indices license) | `REQUIRES_VENDOR_CONFIRMATION` | `NOT_SUPPORTED` | `NOT_SUPPORTED` | `VENDOR_CLAIMED` | `NOT_SUPPORTED` (no NIFTY/SENSEX PIT rosters) |
| **Corporate Actions & ISINs** | `VERIFIED` | `VERIFIED` | `UNKNOWN` | `REQUIRES_VENDOR_CONFIRMATION` | `VERIFIED` (permanent `co_code` + ISIN) | `UNVERIFIED` (splits/div accuracy unverified) |
| **Financial Statements** | `NOT_SUPPORTED` | `NOT_SUPPORTED` | `NOT_SUPPORTED` | `NOT_SUPPORTED` | `VERIFIED` (standalone + consolidated) | `VENDOR_CLAIMED` (Indian GAAP accuracy unverified) |
| **Transport / Auth** | Authorized SFTP / Portal CSV (`NSE_AUTHORIZED_DROP_DIR`) | Authorized SFTP CSV (`BSE_AUTHORIZED_DROP_DIR`) | REST + WebSocket (`OAuth2` daily token, `3 req/s`) | REST + WebSocket (`300-600 rpm`) | Institutional IP/SSO `.txt` export (`CMIE_ARCHIVE_DIR`) | REST JSON/CSV + bulk EOD (`EODHD_API_TOKEN`, `100k req/day`) |
| **Published Pricing** | `UNKNOWN / REQUIRES_VENDOR_CONFIRMATION` | `UNKNOWN / REQUIRES_VENDOR_CONFIRMATION` | **`INR 500/mo`** (Connect plan; Free personal lacks data) | Velocity desktop `INR 1,699–3,299/mo` ≠ API (`~INR 2,000–7,500+/mo` + exchange fees, `REQUIRES_VENDOR_CONFIRMATION`) | `UNKNOWN / REQUIRES_VENDOR_CONFIRMATION` | **`USD 19.99–99.99/mo`** (paid tiers include `delisted=1`) |
| **Redistribution Rights** | `STRICTLY_PROHIBITED` | `STRICTLY_PROHIBITED` | `PROHIBITED` | `PROHIBITED_WITHOUT_ADDON` | `STRICTLY_PROHIBITED` | `PROHIBITED_WITHOUT_ADDON` |

---

## 3. Critical Domain Guardrails Enforced

1. **CMIE Prowessdx (`cmie_prowessdx`)**: Evaluated strictly as a supplementary corporate-history, fundamental, and dead-company research database (`1989/1990+` delimited `.txt` vintages), NOT an official live/intraday exchange OHLCV replacement.
2. **Zerodha Kite Connect (`zerodha_kite_connect`)**: Historical candles (`INR 500/mo`) cover **currently active** broker tokens only; **MUST NOT** be mistaken for delisted-equity or PIT index constituent coverage.
3. **TrueData (`truedata`)**: Velocity desktop TA plugin tiers (`~INR 1,699–3,299/mo`) are strictly separated from commercial Market Data API licensing (`REQUIRES_VENDOR_CONFIRMATION` + statutory exchange fees).
4. **EODHD (`eodhd`)**: Explicitly flagged as a third-party vendor (`NOT` an official exchange feed) whose non-US ~6–7y depth and Indian corporate-action fidelity remain `UNVERIFIED` until audited against official Bhavcopy samples.
