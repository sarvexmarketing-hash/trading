# DELISTED & TRANSITIONED SECURITY COVERAGE BENCHMARK (PHASE 16A)

**Module:** [coverage_benchmark.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/coverage_benchmark.py), [delisted_recovery.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/delisted_recovery.py)  
**Benchmark Universe Scope:** All `17` Phase 15 priority entities + NSE large-cap (`A`), NSE mid-cap (`B`), historical constituents (`C`), delisted (`D`), merged (`E`), renamed (`F`), demerged (`G`), suspended (`H`), ISIN changes (`I`), and BSE-only (`J`).

---

## 1. Epistemic Classification
- **Implemented:** Automated security-level ISIN, symbol lineage, bar count, session completeness, duplicate, and provenance evaluation.
- **Tested & Independently Verified:** Persisted DB bars measured accurately (`0` silent ticker substitutions, `0` fabricated dead-company series).
- **Blocked / Awaiting Procurement:** Pre-event OHLCV recovery requires CMIE Prowessdx, official NSE/BSE Bhavcopy, or audited EODHD (`delisted=1`).

---

## 2. Per-Security Delisted, Transitioned & Priority Benchmark Results

| Cat | Symbol | Exchange | Permanent ISIN | Successor Prohibited | `yahoo_finance_delayed` DB Bars | Licensed Vendors DB Bars | Coverage Status |
| :---: | :--- | :---: | :--- | :--- | ---: | ---: | :--- |
| `C` | `ZEEL` | NSE | `INE256A01028` | — | `0` *(2,471 in probe)* | `0` | `UNRECOVERED_IN_DB_OHLCV` |
| `C` | `IDEA` | NSE | `INE669E01016` | — | `0` *(2,471 in probe)* | `0` | `UNRECOVERED_IN_DB_OHLCV` |
| `D` | `DHFL` | NSE | `INE202B01012` | — | `0` | `0` | `BLOCKED_REQUIRES_LICENSED_BHAVCOPY` |
| `D` | `RELCAPITAL` | NSE | `INE013A01015` | — | `0` | `0` | `BLOCKED_REQUIRES_LICENSED_BHAVCOPY` |
| `E` | `HDFC` | NSE | `INE001A01036` | `HDFCBANK` | `0` | `0` | `PRE_EVENT_OHLCV_BLOCKED` |
| `E` | `LTI` | NSE | `INE214T01019` | `LTIM` | `0` | `0` | `PRE_EVENT_OHLCV_BLOCKED` |
| `E` | `MINDTREE` | NSE | `INE018I01017` | `LTIM` | `0` | `0` | `PRE_EVENT_OHLCV_BLOCKED` |
| `E` | `INFRATEL` | NSE | `INE121J01017` | `INDUSTOWER` | `0` | `0` | `PRE_EVENT_OHLCV_BLOCKED` |
| `E` | `PVR` | NSE | `INE191H01014` | `PVRINOX` | `0` | `0` | `PRE_EVENT_OHLCV_BLOCKED` |
| `F` | `CADILAHC` | NSE | `INE010B01027` | `ZYDUSLIFE` | `0` | `0` | `PRE_EVENT_OHLCV_BLOCKED` |
| `F` | `IBULHSGFIN` | NSE | `INE148I01020` | `SAMMAANCAP` | `0` | `0` | `PRE_EVENT_OHLCV_BLOCKED` |
| `F` | `ZOMATO` | NSE | `INE758T01015` | `ETERNAL` | `0` | `0` | `PRE_EVENT_OHLCV_BLOCKED` |
| `G` | `MOTHERSUMI` | NSE | `INE775A01035` | `MOTHERSON` | `0` | `0` | `PRE_EVENT_OHLCV_BLOCKED` |
| `G` | `TATAMOTORS` | NSE | `INE155A01022` | `TMPV` | `2,467` | `0` | `PUBLIC_DELAYED_ONLY` |
| `H` | `RCOM` | NSE | `INE330H01018` | — | `0` *(2,471 in probe)* | `0` | `PUBLIC_TAIL_ONLY_NEEDS_SUSPENSION_CUTOFF` |
| `H` | `JETAIRWAYS` | NSE | `INE802G01019` | — | `0` *(2,470 in probe)* | `0` | `PUBLIC_TAIL_ONLY_NEEDS_SUSPENSION_CUTOFF` |
| `I` | `YESBANK` | NSE | `INE528G01035` *(prior `INE528G01027`)* | *(NIFTY NEXT 50)* | `0` *(2,471 in probe)* | `0` | `UNRECOVERED_IN_DB_OHLCV` |
| `J` | `BSE500_BENCH`, `SENSEX_EQ_PROBE` | BSE | `None` | — | `0` | `0` | `BSE_EQUITY_FEED_UNINGESTED` |
