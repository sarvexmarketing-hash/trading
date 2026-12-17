# DATA LICENSE COMPLIANCE MATRIX (PHASE 16A)

**Date:** `2026-12-16` · **Execution Rule:** `ALLOW_LIVE_EXECUTION=False`  
**Audit Principle:** Public endpoint reachability (`HTTP 200`) NEVER implies legal permission to store, backtest commercially, or redistribute exchange data.

---

## 1. Epistemic Status
- **Implemented:** Explicit `license_status`, `research_use_permission`, `retention_permission`, and `redistribution_permission` persistence in `provider_evaluation_records`, `market_data_sources`, and adapter runtime guards (`LICENSE_UNVERIFIED` rejection).
- **Tested:** Verified RBAC + fail-closed `403 LICENSE_ERROR` / `503 BLOCKED_MISSING_CREDS` behavior.
- **Unverified / Awaiting Procurement:** Written retention & private research agreements for all 6 candidate providers.

---

## 2. Licensing & Legal Restrictions Matrix

| Provider / Source | Current Status | Official Exchange Authority? | Internal Research Rights | Long-Term Local Retention | Redistribution Rights |
| :--- | :--- | :---: | :--- | :--- | :--- |
| `yahoo_finance_delayed` *(Active Baseline)* | `PUBLIC_DELAYED_NON_COMMERCIAL` | **NO** | Research prototyping only (stale/delayed, non-PIT) | `UNVERIFIED` | **PROHIBITED** |
| `nse_data_analytics` | `UNLICENSED_REQUIRES_SUBSCRIPTION` | **YES** (`NSE`) | Permitted under executed agreement (`REQUIRES_VENDOR_CONFIRMATION`) | `REQUIRES_VENDOR_CONFIRMATION` | **STRICTLY PROHIBITED** without separate redistribution license |
| `bse_india` | `UNLICENSED_REQUIRES_SUBSCRIPTION` | **YES** (`BSE`) | Permitted under executed agreement (`REQUIRES_VENDOR_CONFIRMATION`) | `REQUIRES_VENDOR_CONFIRMATION` | **STRICTLY PROHIBITED** without separate redistribution license |
| `zerodha_kite_connect` | `UNLICENSED_REQUIRES_SUBSCRIPTION` | Active broker feed (`NSE`/`BSE`) | `VERIFIED` for personal developer use; commercial firm use `REQUIRES_VENDOR_CONFIRMATION` | `VERIFIED` local caching recommended in Kite docs; commercial retention `REQUIRES_VENDOR_CONFIRMATION` | **PROHIBITED** |
| `truedata` | `UNLICENSED_REQUIRES_SUBSCRIPTION` | Authorized vendor (`NSE`/`BSE`) | `VENDOR_CLAIMED` (subject to signup use-case declaration) | `REQUIRES_VENDOR_CONFIRMATION` | **PROHIBITED** without vendor add-on |
| `cmie_prowessdx` | `UNLICENSED_REQUIRES_SUBSCRIPTION` | Research database (not official exchange feed) | `VERIFIED` institutional empirical research; private quant firm eligibility `REQUIRES_VENDOR_CONFIRMATION` | `REQUIRES_VENDOR_CONFIRMATION` | **STRICTLY PROHIBITED** (seat/IP-bound) |
| `eodhd` | `UNLICENSED_REQUIRES_SUBSCRIPTION` | **NO** (Third-party aggregator) | `VERIFIED` under paid subscription (`$19.99–$99.99/mo`) | `REQUIRES_VENDOR_CONFIRMATION` (post-cancellation archive storage unverified) | **PROHIBITED** without commercial add-on |
