# POINT-IN-TIME DATA & UNIVERSE INTEGRITY AUDIT (PHASE 13)

**Module:** [pit_universe.py](file:///Users/javedsayed/Downloads/trade/backend/app/quant/governance/pit_universe.py) · Table: `pit_universe_registry`  
**Endpoint:** `GET /api/v1/quant/governance/dataset-integrity`

---

## 1. Verified Facts

- Implemented normalized `PointInTimeUniverseRecord` tracking `exchange` (`NSE`/`BSE`), `symbol`, `isin`, `former_names`, `former_symbols`, `corporate_events`, `historical_index_membership`, `historical_sector`, `valid_from`, `valid_to`, `listing_status`, `data_status`, `bars_present`, `expected_bars`, `completeness_score`, and `corporate_action_adjusted`.
- Five explicit classifications enforced (`POINT_IN_TIME_VERIFIED`, `PARTIALLY_VERIFIED`, `SURVIVORSHIP_BIASED`, `INCOMPLETE_HISTORY`, `UNVERIFIED`).
- `filter_pit_eligible_symbols(records, as_of_date)` strictly excludes pre-IPO dates (`as_of < valid_from`), post-delisting/merger dates (`as_of > valid_to`), `SUSPENDED`, and `UNVERIFIED` securities (`test_pit_universe_validity_and_missing_data_classification` verified).

---

## 2. Measured Results (`pit_universe_registry`, 62 Total Records)

- **Overall Classification:** **`SURVIVORSHIP_BIASED`** (automatically blocks `POINT_IN_TIME_VERIFIED`)
- **NSE Universe Completeness Score:** **`0.7803` (`78.0%`)** across `60` NSE tracked records (`2,467` expected trading bars over `2016-12-19..2026-12-11`)
- **Status Distribution:**
  - `PARTIALLY_VERIFIED`: **`44`** records (`38` active DB equities with `>=2,000` Yahoo split/dividend-adjusted bars lacking quarterly index rebalance timestamps + `YESBANK`, `ZEEL`, `IDEA`, etc.)
  - `SURVIVORSHIP_BIASED`: **`7`** delisted/merged historical NSE index members missing from Yahoo (`DHFL`, `RELCAPITAL`, `HDFC`, `LTI`, `MINDTREE`, `INFRATEL`, `PVR`)
  - `INCOMPLETE_HISTORY`: **`6`** truncated/suspended series (`ETERNAL` `1,332` bars from `2021-07-23`; `KPITTECH` `1,890` bars from `2019-04-22`; `RCOM` & `JETAIRWAYS` suspended tails; `SENSEX_UNIVERSE` `804` bars from `2023-09-04` + active check)
  - `UNVERIFIED`: **`5`** records (`CADILAHC`, `MOTHERSUMI`, `IBULHSGFIN`, `TATAMOTORS`, `ZOMATO` legacy pre-rename/demerger tickers returning `0` bars on Yahoo + BSE `BOM_EQUITY_FEED` `0` bars)

---

## 3. Incomplete Evidence

- **Missing Historical Constituent Rosters**: Exact quarterly NIFTY 50 / NIFTY Next 50 / NIFTY Midcap 100 addition/removal dates prior to 2026 cannot be verified purely from Yahoo Finance OHLCV endpoints.
- **BSE Cash Equities**: Historical `.BO` equities are uningested (`BOM_EQUITY_FEED = 0` bars, marked `UNVERIFIED`); no synthetic prices were generated.
- **Pre-Merger Entities**: `HDFC.NS` (`~6.5` years pre-Jul 2023 merger), `LTI.NS`, `MINDTREE.NS`, `INFRATEL.NS`, `PVR.NS` return HTTP 404/empty on Yahoo Finance.

---

## 4. Assumptions

- Yahoo Finance `auto_adjust=True`/adjusted close reasonably handles standard splits and bonuses on surviving NSE tickers (`HAL` 2:1 split Sep 2023, `DIXON` 5:1 split Mar 2021, `BSE` 2:1 bonuses Mar 2022 & May 2025).
- Where a security (`RCOM`, `JETAIRWAYS`) continues returning flat/zero-liquidity vendor bars post-insolvency halt, historical simulation relies on `valid_to` + `enforce_zero_vol_block` rules.

---

## 5. Known Limitations

- Active NSE backtests remain exposed to upward return bias because IPO winners (`BSE`, `ETERNAL`, `HAL`, `DIXON`) enter cleanly once Yahoo lists them while contemporary insolvencies (`DHFL`, `RELCAPITAL`) are invisible to `yfinance`.
- Automated research auditor (`run_automated_research_audit`) raises `CRITICAL SURVIVORSHIP_BIAS_DELISTED_MERGED` and `HIGH MISSING_OR_TRUNCATED_UNIVERSE_HISTORY`, blocking lifecycle promotion across **all** strategies.

---

## 6. Recommendations

1. Ingest official NSE historical Bhavcopy archives (with corporate action adjustment factor tables and dead ISIN continuity) plus BSE historical `.BO` EOD archives.
2. Re-run `sync_and_score_pit_universe` once dead constituents reach `bars_present > 0` and historical index snapshots are loaded; only then can Gate 2 (`POINT_IN_TIME_VERIFIED & score >= 0.90`) turn green.
