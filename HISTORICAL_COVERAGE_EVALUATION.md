# HISTORICAL COVERAGE EVALUATION (PHASE 16A)

**Module:** [coverage_benchmark.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/coverage_benchmark.py) · Endpoint: `GET /api/v1/data-foundation/coverage-benchmark`  
**Anti-Masking Principle:** Coverage is NEVER collapsed into one headline score. Every category (`A..J`) is calculated separately from **persisted database OHLCV + verified SecurityMaster identity**.

---

## 1. Epistemic Status
- **Implemented:** 28-security deterministic benchmark spanning categories `A` (NSE Large-Cap), `B` (NSE Mid-Cap), `C` (Historical Index Constituents), `D` (Delisted), `E` (Merged), `F` (Renamed), `G` (Demerged), `H` (Suspended), `I` (ISIN Changes), and `J` (BSE-Only), encompassing all `17` Phase 15 priority entities.
- **Independently Verified:** Executed via `run_phase16a_evaluation.py` against live PostgreSQL tables (`HistoricalCandle`, `RawAdjustedBarStore`, `SecurityMaster`, `HistoricalIndexMembership`, `CorporateActionLedger`).
- **Blocked / Unrecovered:** Zero ingested bars exist in DB for any delisted/merged/renamed entity or any of the 6 unlicensed candidates.

---

## 2. Empirical Benchmark Results by Category (`run_phase16a_evaluation.py`)

| Provider Evaluated | Active NSE (`13`) | Delisted / Merged / Renamed / Susp (`13`) | PIT Index Constituents (`26`) | Corporate Actions (`26`) | BSE-Only (`2`) | Session Completeness (Active Covered) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `yahoo_finance_delayed` *(Only Active DB Feed)* | **`76.92%`** (`10/13`) | **`0.0%`** (`0/13`) | **`0.0%`** (`0/26`) | **`23.08%`** (`6/26`) | **`0.0%`** (`0/2`) | **`94.52%`** (`10` covered active stocks) |
| `nse_data_analytics` *(Unlicensed / 0 Bars)* | `0.0%` (`0/13`) | `0.0%` (`0/13`) | `0.0%` (`0/26`) | `0.0%` (`0/26`) | `0.0%` (`0/2`) | `0.0%` |
| `bse_india` *(Unlicensed / 0 Bars)* | `0.0%` (`0/13`) | `0.0%` (`0/13`) | `0.0%` (`0/26`) | `0.0%` (`0/26`) | `0.0%` (`0/2`) | `0.0%` |
| `zerodha_kite_connect` *(Unlicensed / 0 Bars)* | `0.0%` (`0/13`) | `0.0%` (`0/13`) | `0.0%` (`0/26`) | `0.0%` (`0/26`) | `0.0%` (`0/2`) | `0.0%` |
| `truedata` *(Unlicensed / 0 Bars)* | `0.0%` (`0/13`) | `0.0%` (`0/13`) | `0.0%` (`0/26`) | `0.0%` (`0/26`) | `0.0%` (`0/2`) | `0.0%` |
| `cmie_prowessdx` *(Unlicensed / 0 Bars)* | `0.0%` (`0/13`) | `0.0%` (`0/13`) | `0.0%` (`0/26`) | `0.0%` (`0/26`) | `0.0%` (`0/2`) | `0.0%` |
| `eodhd` *(Unlicensed / 0 Bars)* | `0.0%` (`0/13`) | `0.0%` (`0/13`) | `0.0%` (`0/26`) | `0.0%` (`0/26`) | `0.0%` (`0/2`) | `0.0%` |

### Key Analytical Finding on `yahoo_finance_delayed`:
Even among **active** NSE benchmark stocks (`13` targets), only **`10 / 13` (`76.92%`)** exist with ingested bars in `HistoricalCandle` (`RELIANCE`, `TCS`, `INFY`, `HDFCBANK`, `ICICIBANK`, `MCX`, `SUZLON`, `TATAMOTORS` @ `2,467` bars; `DIXON` @ `2,281` bars; `HAL` @ `2,149` bars). Demoted NIFTY 50 active equities `YESBANK`, `ZEEL`, and `IDEA` have verified ISINs (`60/60`) and Phase 12 `yfinance` probe counts (`2,471`) recorded in `HistoricalConstituent`, but **`0` bars persisted in `HistoricalCandle`** — proving strict empirical measurement against persisted OHLCV series.
