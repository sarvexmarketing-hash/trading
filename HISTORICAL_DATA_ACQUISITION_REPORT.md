# HISTORICAL DATA ACQUISITION REPORT (PHASE 16B)

**Module:** [acquisition_engine.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/acquisition_engine.py), [jobs.py](file:///Users/javedsayed/Downloads/trade/backend/app/tasks/jobs.py)  
**Tables:** `data_acquisition_jobs`, `unified_market_bars`, `unified_corporate_fundamentals`, `raw_data_archives`

---

## 1. Unified Acquisition Engine & Background Worker Capabilities Implemented

- **Discovery, Validation & Archiving:** Validates OHLC invariants (`low <= min(o,c) <= max(o,c) <= high`, `volume >= 0`), filters NSE/BSE market holidays, maps point-in-time ISINs (`resolve_security_pit`), archives immutable raw JSON/CSV bytes (`chmod 0o444`, SHA-256), and deduplicates idempotently on `(provider_id, exchange, normalized_symbol, timeframe, timestamp_utc)`.
- **Checkpointed Job Resumption & Concurrency Lock:** Prevents overlapping `QUEUED`/`RUNNING` jobs for `(provider_id, dataset_type, timeframe)`, persists completed symbols in `checkpoint_state`, supports clean `CANCELLED` & `INTERRUPTED` -> `resume` without duplicating prior symbols, and dispatches asynchronously via `celery_app` when workers respond or daemon thread otherwise.

---

## 2. Live Database Acquisition Counts (`run_phase16b_acquisition.py`)

| Dataset Table | Records Acquired in Phase 16B | Active Source Provenance | Acquisition Status |
| :--- | ---: | :--- | :--- |
| `unified_market_bars` (Daily Licensed) | **`0`** | None configured | `BLOCKED_UNLICENSED` |
| `unified_market_bars` (Intraday Licensed `1m`–`1h`) | **`0`** | None configured | `BLOCKED_UNLICENSED` |
| `unified_corporate_fundamentals` | **`0`** | None configured | `BLOCKED_UNLICENSED` |
| `historical_candles` (Preserved Public Baseline) | **`164,884`** *(existing pre-16B)* | `yahoo_finance_delayed` (`44` eq + `10` idx) | `PUBLIC_DELAYED_NON_COMMERCIAL` |
| `data_acquisition_jobs` (Production Failed / Queued) | **`0`** | Awaits owner credentials | `READY` |
