# PHASE 16B READINESS & PROCUREMENT RECOMMENDATION

**Date:** `2026-12-16`  
**Phase 16A Status:** Complete & Audited (`ALLOW_LIVE_EXECUTION=False`)  
**Phase 16B Execution Gate:** **LOCKED — MUST NOT START AUTOMATICALLY**

---

## 1. Mandatory Entry Checklist Before Phase 16B May Begin

Phase 16B (paid acquisition & genuine multi-source ingestion) remains gated until **all 8 owner prerequisites** are explicitly completed:
1. Owner selects provider combination and confirms monthly/annual budget.
2. Formal quotation or approved pricing tier recorded in `VendorProcurementRecord` (`QUOTATION_RECEIVED`).
3. Written licensing confirmation covering private research, internal storage, and historical retention (`LEGAL_REVIEW -> APPROVED`).
4. Authorized API credentials (`.env`) or exchange SFTP/archive CSV drops provisioned without touching source code.
5. Authentic vendor sample files obtained (`SAMPLE_RECEIVED`).
6. Sample files pass `POST /api/v1/data-foundation/sample-validation` (`ACCEPTED_SAMPLE_ONLY` across ISIN, OHLC, duplicates, CA discontinuities).
7. Confirmed historical depth & dead-ISIN completeness from sample evaluation.
8. Owner grants ingestion approval (`INGESTION_APPROVED`).

---

## 2. Recommended Provider Combinations (Cost-Benefit Analysis)

### Recommended Stack A — Institutional Research-Grade Priority (`Option B`)
- **Providers:** **NSE Data & Analytics / NSE Indices** + **CMIE Prowessdx** + *(optional intraday execution)* **Zerodha Kite Connect (`INR 500/mo`)**.
- **Why:** Solves all 3 empirical research flaws of Yahoo Finance simultaneously:
  1. `NSE Data & Analytics` provides authoritative exchange Bhavcopy raw OHLCV + official corporate actions; `NSE Indices` provides true point-in-time NIFTY 50/100/200/500 addition/deletion history.
  2. `CMIE Prowessdx` provides survivorship-free dead/merged corporate lineage (`DHFL`, `RELCAPITAL`, `HDFC`, `LTI`, `MINDTREE`, `INFRATEL`, `PVR`) and standardized fundamentals back to 1989/1990.
  3. `Zerodha Kite Connect` (`INR 500/mo`) supplies official low-cost `1m`–`1h` intraday & real-time paper-trading candles for active symbols without high institutional streaming fees.
- **Cost Note:** Kite Connect `INR 500/mo` is verified; NSE Data, NSE Indices, and CMIE institutional fees `REQUIRES_VENDOR_CONFIRMATION`.

### Recommended Stack B — Low-Budget Exploratory Alternative (`Option A`)
- **Providers:** **EODHD (`USD 19.99–99.99/mo`)** + **Zerodha Kite Connect (`INR 500/mo`)**.
- **Why:** If institutional exchange quotes exceed owner budget, EODHD's published `$19.99/mo` EOD tier enables rapid exploratory retrieval of `delisted=1` NSE/BSE tickers (~6–7y depth) for sample auditing via `sample-validation`.
- **Warning:** Neither EODHD nor Kite supplies official PIT NIFTY index constituent intervals, nor does EODHD substitute for official exchange Bhavcopy without reconciliation.

### Recommended Stack C — Full Dual-Exchange Institutional (`Option C`)
- **Providers:** **NSE Data & Analytics** + **BSE India** + **CMIE Prowessdx** + **TrueData Market API**.
- **When to Choose:** Only if expanding live intraday research/paper trading across full BSE `.BO` equities & sub-ms Options/F&O depth where Kite's `3 req/s` historical rate limit or single-developer terms become binding.

---

## 3. Recommended Procurement Sequence (Step-by-Step)
1. **Owner Decides Budget Tier** (Low-budget `<INR 10k/mo` vs Institutional Research tier).
2. **Submit Written Inquiries (`INFORMATION_REQUESTED`)** for quotes + sample extracts from `NSE Data & Analytics / NSE Indices`, `CMIE Prowessdx`, and (if BSE/tick needed) `BSE India` / `TrueData` — verifying private research retention & dead-ISIN inclusion in writing.
3. **Validate Samples First (`SAMPLE_VALIDATION`)** through Phase 16A's SHA-256 pipeline (`POST /api/v1/data-foundation/sample-validation`) before signing annual contracts.
4. **Optionally Trial EODHD + Kite Connect** solely on active/exploratory probes under strict non-official labeling while waiting for exchange contract execution.
5. **Trigger Phase 16B Ingestion Only Once Sample & License Checks Pass**, then mint `SNAP-NSE-BSE-LICENSED-V2` once all 12 gates pass.
