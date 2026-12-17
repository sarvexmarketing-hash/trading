# SECURITY MASTER & POINT-IN-TIME IDENTITY AUDIT (PHASE 14)

**Modules:** [security_master.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/security_master.py)  
**Tables:** `security_master`, `security_symbol_history`  
**Endpoint:** `GET /api/v1/data-foundation/security-master/resolve?exchange=NSE&symbol=...&as_of_date=...`

---

## 1. Summary Coverage

- **Total Tracked Securities:** **`60`** (`NSE` active equities + delisted/merged/renamed historical entities)
- **Permanent ISINs Verified:** **`57 / 60`**
- **Missing ISINs (Explicitly Flagged `HIGH SYMBOL_MAPPING_ERROR` by Reconciliation):** `3` legacy demoted/distressed tickers (`YESBANK`, `ZEEL`, `IDEA` awaiting official NSDL/CDSL extract verification).

---

## 2. Point-in-Time Symbol Resolution Verification

Ticker symbols are treated strictly as mutable labels scoped to `[valid_from, valid_to]` in `security_symbol_history`, anchored to immutable `(exchange, isin, security_id)` in `security_master`:

| Query `(Exchange, Symbol, Date)` | Resolved Security ID / ISIN? | Matched Entity | Expected Behavior Verified |
| :--- | :--- | :--- | :--- |
| `(NSE, ZOMATO, 2023-06-01)` | YES — `INE758T01015` | `ETERNAL` | Pre-rename ticker `ZOMATO` resolves cleanly inside `[2021-07-23..2025-03-19]` |
| `(NSE, ETERNAL, 2023-06-01)` | `None` (NOT active yet) | — | Prevents future ticker `ETERNAL` lookahead prior to Mar 2025 rename |
| `(NSE, ETERNAL, 2026-01-15)` | YES — `INE758T01015` | `ETERNAL` | Post-rename active resolution `[2025-03-20..∞)` |
| `(NSE, HDFC, 2020-01-15)` | YES — `INE001A01036` | `HDFC` | Standalone pre-merger entity valid inside `[1996-04-22..2023-07-12]` |
| `(NSE, HDFC, 2024-06-01)` | `None` (merged) | — | Excludes extinguished `HDFC` after Jul 2023 merger into `HDFCBANK` |
| `(NSE, DHFL, 2022-06-01)` | `None` (delisted) | — | Excludes `DHFL` (`INE202B01012`) post Jun 2021 IBC extinguishment |

---

## 3. Limitations & Next Steps

- BSE equity `.BO` ISIN cross-mapping remains unpopulated until BSE Equity Bhavcopy archives are ingested.
- Automated `SYMBOL_MAPPING_ERROR` issues remain flagged on `YESBANK`, `ZEEL`, and `IDEA` until linked to official exchange security master CSV drops.
