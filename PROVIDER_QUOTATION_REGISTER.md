# PROVIDER QUOTATION & PROCUREMENT REGISTER (PHASE 16A)

**Table:** `vendor_procurement_records` · **Module:** [procurement_registry.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/procurement_registry.py)  
**Endpoints:** `GET /api/v1/data-foundation/procurement`, `POST /api/v1/data-foundation/procurement`  
**Owner Action Rule:** Monthly data budget is currently **undecided**. Zero vendors have been contacted automatically, zero API secrets are stored in procurement records, and zero fabricated quotations exist.

---

## 1. Epistemic Classification
- **Implemented:** 9-state procurement ledger (`NOT_CONTACTED` -> `INFORMATION_REQUESTED` -> `QUOTATION_RECEIVED` -> `SAMPLE_RECEIVED` -> `SAMPLE_VALIDATION` -> `LEGAL_REVIEW` -> `APPROVED` / `REJECTED` / `DEFERRED`), secret-key guard (`FORBIDDEN_SECRET_KEYS`), and authenticated RBAC `POST` updates.
- **Tested:** Verified rejection of secret keys (`api_key`, `access_token`, `password`, etc.), invalid status checks, and manual quotation entry in `test_procurement_workflow_secret_rejection_and_manual_quote`.
- **Vendor-Confirmed:** **NONE.**
- **Awaiting Procurement:** Owner approval to send RFQ / sample requests for the top candidate stack.

---

## 2. Live Persisted Procurement Ledger (`total_records = 6`)

| Code | Provider | Contact Status | Quote Received? | Known Published Fees | Unknown Fees Requiring Quote | Sample Req? | Approval Status |
| :--- | :--- | :--- | :---: | :--- | :--- | :---: | :--- |
| `PROC-NSE-DA-01` | `nse_data_analytics` | `NOT_CONTACTED` | NO | None publicly listed | One-time 10Y CM Bhavcopy + Annual NSE Indices constituent license + GST | YES | `AWAITING_OWNER_DECISION` |
| `PROC-BSE-IN-01` | `bse_india` | `NOT_CONTACTED` | NO | None publicly listed | BSE Historical Equity Bhavcopy + SENSEX/BSE 500 constituent fees + GST | YES | `AWAITING_OWNER_DECISION` |
| `PROC-CMIE-PDX-01` | `cmie_prowessdx` | `NOT_CONTACTED` | NO | None publicly listed | Institutional private quant research seat / export subscription + GST | YES | `AWAITING_OWNER_DECISION` |
| `PROC-KITE-01` | `zerodha_kite_connect` | `NOT_CONTACTED` | NO | `INR 500/mo` (`INR 6,000/yr` + 18% GST) | Multi-user firm commercial compliance (if beyond personal developer app) | NO | `AWAITING_OWNER_DECISION` |
| `PROC-TRUEDATA-01` | `truedata` | `NOT_CONTACTED` | NO | None binding for commercial API (Velocity desktop excluded) | Commercial Market Data API tier + Extended Intraday add-on + Statutory NSE/BSE exchange compliance fees | YES | `AWAITING_OWNER_DECISION` |
| `PROC-EODHD-01` | `eodhd` | `NOT_CONTACTED` | NO | `USD 19.99/mo` (EOD) – `USD 99.99/mo` (All-In-One) | Commercial retention rights post-cancellation & tax rules | YES | `AWAITING_OWNER_DECISION` |
