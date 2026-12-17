# MULTI-PROVIDER INTEGRATION REPORT (PHASE 16B)

**Module:** [provider_adapters_v2.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/provider_adapters_v2.py)  
**Base Interface (`15` Methods):** `initialize()`, `validate_configuration()`, `authenticate()`, `verify_license()`, `health_check()`, `get_instruments()`, `get_historical_ohlcv()`, `get_intraday_data()`, `get_corporate_actions()`, `get_index_constituents()`, `get_fundamentals()`, `get_delisted_instruments()`, `get_request_limits()`, `normalize_response()`, `get_data_coverage()`.

---

## 1. Six-Provider Implementation & Genuine Capability Matrix

| Provider ID | Adapter Class | Real Delivery / Transport | Supported Datasets | Explicit `NOT_SUPPORTED` / `REQUIRES_VENDOR_CONFIRMATION` | Test Coverage Verification |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `nse_data_analytics` | `NseDataAnalyticsAdapter` | Authorized SFTP/Portal CSV Drop (`NSE_AUTHORIZED_DROP_DIR`) | NSE EOD Bhavcopy, ISINs, Delisted Dates, Corp Actions | `get_intraday_data` -> `NOT_SUPPORTED`; `get_fundamentals` -> `NOT_SUPPORTED`; `get_index_constituents` -> `REQUIRES_VENDOR_CONFIRMATION` | CSV drop ingestion + invalid intraday check (`test_all_six_provider_adapters_mocked_and_drop_archives`) |
| `bse_india` | `BseIndiaAdapter` | Authorized BSE Equity Bhavcopy CSV Drop (`BSE_AUTHORIZED_DROP_DIR`) | BSE EOD Bhavcopy, BSE ISINs, BSE Delisted Dates | Refuses NSE requests (`NOT_SUPPORTED`); `get_fundamentals` -> `NOT_SUPPORTED`; `get_index_constituents` -> `REQUIRES_VENDOR_CONFIRMATION` | Independent BSE CSV drop + NSE rejection test |
| `zerodha_kite_connect` | `ZerodhaKiteAdapter` | Kite Connect v3 OAuth2 + HTTPS REST (`3 req/s` throttled) | Active NSE/BSE Instruments, EOD & `1m`–`1h` Intraday | `get_delisted_instruments` -> `NOT_SUPPORTED`; `get_index_constituents` -> `NOT_SUPPORTED`; `get_fundamentals` -> `NOT_SUPPORTED` | `httpx.MockTransport` `/user/profile` + intraday candle normalization + delisted boundary |
| `truedata` | `TrueDataAdapter` | TrueData Commercial REST API (`auth.truedata.in`, `history.truedata.in`; excludes desktop Velocity) | NSE/BSE EOD & Tick/`1m`–`1h` Intraday | `get_index_constituents` -> `NOT_SUPPORTED`; `get_fundamentals` -> `NOT_SUPPORTED`; `get_delisted_instruments` -> `REQUIRES_VENDOR_CONFIRMATION` | `httpx.MockTransport` OAuth + `/getbars` intraday test |
| `eodhd` | `EodhdAdapter` | EODHD REST JSON/CSV (`is_official_exchange=False`) | EOD `.NSE`/`.BSE`, Intraday, `delisted=1`, Splits/Dividends, Fundamentals | `get_index_constituents` -> `NOT_SUPPORTED` | `httpx.MockTransport` `/exchange-symbol-list?delisted=1` + `/eod/DHFL.NSE` |
| `cmie_prowessdx` | `CmieProwessdxAdapter` | Delimited `.txt` / `.csv` Wizard Export (`CMIE_ARCHIVE_DIR`; NO invented REST API) | Survivorship-Free Companies, Statements, Fundamentals, EOD Supplementary Prices | `get_intraday_data` -> `NOT_SUPPORTED` | Tab-delimited `.txt` Prowessdx fundamental + DHFL parse check |
