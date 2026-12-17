# DELISTED SECURITY RECOVERY REPORT (PHASE 16B)

**Table:** `delisted_recovery_statuses` · **Module:** [acquisition_engine.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/acquisition_engine.py) (`refresh_delisted_recovery_statuses`)  
**Policy:** Surviving tickers are **NEVER** substituted for predecessor historical entities; missing delisted series are **NEVER** backfilled synthetically.

---

## 1. Recovery Classification Summary (`17` Priority Entities)

In production PostgreSQL (`run_phase16b_acquisition.py`), **`status_counts = {'LICENSE_BLOCKED': 12, 'SURVIVORSHIP_BIASED': 5}`**:

| Classification | Count | Entities | Reason |
| :--- | ---: | :--- | :--- |
| `VERIFIED_COMPLETE` | **`0`** | — | Zero licensed `>=500` bar dead-ISIN series recovered yet |
| `VERIFIED_PARTIAL` | **`0`** *(verified in mock tests on `DHFL`)* | — | Recovery pipeline proven in `test_phase16b_multi_provider.py`, awaiting licensed files |
| `LICENSE_BLOCKED` | **`12`** | `DHFL`, `RELCAPITAL`, `HDFC`, `LTI`, `MINDTREE`, `INFRATEL`, `PVR`, `CADILAHC`, `MOTHERSUMI`, `IBULHSGFIN`, `TATAMOTORS`, `ZOMATO` | Zero recovered bars in `unified_market_bars`; NSE Bhavcopy / CMIE Prowessdx / EODHD license missing |
| `SURVIVORSHIP_BIASED` | **`5`** | `RCOM`, `JETAIRWAYS`, `YESBANK`, `ZEEL`, `IDEA` | Only Yahoo delayed public probes/tails recorded without official NSE Bhavcopy suspension cutoff (`unified_market_bars = 0`) |

*(Note: When licensed CSV data is provided in isolated pytest fixtures (`test_acquisition_job_interruption_resumption_dedup_invalid_ohlcv_and_bridge`), `DHFL` transitions accurately to `VERIFIED_PARTIAL` and `resolve_research_series_with_provenance` reads it from `UnifiedMarketBar` with explicit provenance.)*
