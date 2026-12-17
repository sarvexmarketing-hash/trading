# DELISTED & TRANSITIONED SECURITY RECOVERY REPORT (PHASE 15)

**Date:** 2026-12-15  
**Module:** [security_master.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/security_master.py), [delisted_recovery.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/delisted_recovery.py)  
**Endpoint:** `GET /api/v1/data-foundation/delisted-recovery`  
**Audit Coverage:** `17` priority NSE entities (`14` delisted/merged/renamed/demerged historical records + `3` ISIN-resolution targets `YESBANK`, `ZEEL`, `IDEA`)

---

## 1. YESBANK, ZEEL, and IDEA ISIN Mapping Resolution

Phase 14 flagged `3` `HIGH SYMBOL_MAPPING_ERROR` rows (`REC-76F69FA94C`) because official ISIN identifiers for `YESBANK`, `ZEEL`, and `IDEA` had not been mapped. In Phase 15, permanent ISINs and exchange listing dates were verified and persisted into `security_master` and `security_symbol_history`:

| Symbol | Resolved Permanent ISIN | Historical Prior ISIN (Pre-Split) | Exchange Listing Date (`valid_from`) | `valid_to` (Active Entity) | PIT Verification @ `2019-06-01` | Status in Phase 15 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `YESBANK` | **`INE528G01035`** | `INE528G01027` *(pre-5:1 split `2017-09-21`)* | `2005-07-12` | `None` *(Active; demoted from NIFTY 50 Mar 2020)* | `YES` (`INE528G01035`) | `ACTIVE` (`PARTIALLY_VERIFIED`) |
| `ZEEL` | **`INE256A01028`** | — | `1998-09-09` | `None` *(Active; demoted from NIFTY 50 Sep 2020)* | `YES` (`INE256A01028`) | `ACTIVE` (`PARTIALLY_VERIFIED`) |
| `IDEA` | **`INE669E01016`** | — | `2007-03-09` | `None` *(Active; demoted from NIFTY 50)* | `YES` (`INE669E01016`) | `ACTIVE` (`PARTIALLY_VERIFIED`) |

- **Result:** `SecurityMaster` now tracks **`60 / 60` verified ISINs** (`missing_isin = 0`).
- **Updated Reconciliation (`REC-85F512D392`):** Total flagged issues fell from **`22`** to **`19`**, and **`SYMBOL_MAPPING_ERROR` dropped from `3` to `0`**.

---

## 2. Priority Historical Entity Recovery Ledger (`17 / 17` ISINs Resolved, `12` Unrecovered OHLCV)

Surviving company tickers are **never substituted** for historical entities prior to mergers or renames (`survivor_substitution_prohibited = true`). Where historical OHLCV bars remain absent, the gap stays explicitly blocked:

| Symbol | Permanent ISIN | Lifecycle Status | Listing -> Transition Date | Prohibited Successor Alias | Yahoo Delayed Bars | Recovery Classification & Required Action |
| :--- | :--- | :--- | :--- | :--- | ---: | :--- |
| `DHFL` | `INE202B01012` | `DELISTED` | `2006-01-01` -> `2021-06-14` | — | `0` | `BLOCKED_REQUIRES_LICENSED_BHAVCOPY` |
| `RELCAPITAL` | `INE013A01015` | `DELISTED` | `2007-01-01` -> `2024-02-27` | — | `0` | `BLOCKED_REQUIRES_LICENSED_BHAVCOPY` |
| `HDFC` | `INE001A01036` | `MERGED` | `1996-04-22` -> `2023-07-12` | `HDFCBANK` | `0` | `PRE_EVENT_OHLCV_BLOCKED_REQUIRES_BHAVCOPY` |
| `LTI` | `INE214T01019` | `MERGED` | `2016-07-21` -> `2022-11-14` | `LTIM` | `0` | `PRE_EVENT_OHLCV_BLOCKED_REQUIRES_BHAVCOPY` |
| `MINDTREE` | `INE018I01017` | `MERGED` | `2007-03-07` -> `2022-11-14` | `LTIM` | `0` | `PRE_EVENT_OHLCV_BLOCKED_REQUIRES_BHAVCOPY` |
| `INFRATEL` | `INE121J01017` | `MERGED` | `2012-12-28` -> `2020-11-19` | `INDUSTOWER` | `0` | `PRE_EVENT_OHLCV_BLOCKED_REQUIRES_BHAVCOPY` |
| `PVR` | `INE191H01014` | `MERGED` | `2006-01-04` -> `2023-02-06` | `PVRINOX` | `0` | `PRE_EVENT_OHLCV_BLOCKED_REQUIRES_BHAVCOPY` |
| `CADILAHC` | `INE010B01027` | `RENAMED` | `2000-04-18` -> `2022-02-23` | `ZYDUSLIFE` | `0` | `PRE_EVENT_OHLCV_BLOCKED_REQUIRES_BHAVCOPY` |
| `MOTHERSUMI` | `INE775A01035` | `DEMERGED` | `1993-08-19` -> `2022-05-18` | `MOTHERSON` | `0` | `PRE_EVENT_OHLCV_BLOCKED_REQUIRES_BHAVCOPY` |
| `IBULHSGFIN` | `INE148I01020` | `RENAMED` | `2013-07-23` -> `2024-07-08` | `SAMMAANCAP` | `0` | `PRE_EVENT_OHLCV_BLOCKED_REQUIRES_BHAVCOPY` |
| `TATAMOTORS` | `INE155A01022` | `ACTIVE` *(demerger transition)* | `1996-04-22` -> `None` | `TMPV` | `0` | `PUBLIC_DELAYED_ONLY_NO_LICENSED_EXCHANGE_FEED` |
| `ZOMATO` | `INE758T01015` | `RENAMED` | `2021-07-23` -> `None` *(sym change Mar 2025)* | `ETERNAL` | `0` | `PRE_EVENT_OHLCV_BLOCKED_REQUIRES_BHAVCOPY` |
| `RCOM` | `INE330H01018` | `DELISTED` | `2006-03-01` -> `2020-03-02` | — | `2471` | `PUBLIC_TAIL_ONLY_NEEDS_SUSPENSION_CUTOFF` |
| `JETAIRWAYS` | `INE802G01019` | `DELISTED` | `2005-03-14` -> `2024-11-07` | — | `2470` | `PUBLIC_TAIL_ONLY_NEEDS_SUSPENSION_CUTOFF` |
| `YESBANK` | `INE528G01035` | `ACTIVE` | `2005-07-12` -> `None` | *(NIFTY NEXT 50)* | `2471` | `PUBLIC_DELAYED_ONLY_NO_LICENSED_EXCHANGE_FEED` |
| `ZEEL` | `INE256A01028` | `ACTIVE` | `1998-09-09` -> `None` | — | `2471` | `PUBLIC_DELAYED_ONLY_NO_LICENSED_EXCHANGE_FEED` |
| `IDEA` | `INE669E01016` | `ACTIVE` | `2007-03-09` -> `None` | — | `2471` | `PUBLIC_DELAYED_ONLY_NO_LICENSED_EXCHANGE_FEED` |

**Summary:** Permanent security identities and ISINs are **`17 / 17` resolved**, while historical price series for the **`12`** zero-bar entities remain unrecovered until authorized NSE CM Bhavcopy, CMIE Prowessdx, or EODHD (`delisted=1`) data is licensed and ingested.
