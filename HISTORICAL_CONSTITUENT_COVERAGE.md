# HISTORICAL INDEX CONSTITUENT COVERAGE REPORT (PHASE 14)

**Module:** [constituents.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/constituents.py) · Table: `historical_index_memberships`  
**Endpoint:** `GET /api/v1/data-foundation/constituents`

---

## 1. Coverage & Verification Breakdown (`75` Total Membership Intervals)

| Classification | Row Count | Meaning & Limitations |
| :--- | ---: | :--- |
| `POINT_IN_TIME_VERIFIED` | **`0`** | No official NSE Indices / BSE monthly historical rebalance file ingested yet. |
| `PARTIALLY_VERIFIED` | **`69`** | Active/demoted NSE stocks bounded by known IPO listing & exit dates (`NIFTY 50`, `NIFTY NEXT 50`, `NIFTY MIDCAP`, `NIFTY BANK`, `NIFTY IT`, `NIFTY PHARMA`, `NIFTY AUTO`, `NIFTY FMCG`, `NIFTY METAL`). Historical additions/removals prior to 2026 still unverified without NSE Indices archive. |
| `SURVIVORSHIP_BIASED` | **`3`** | Documented removed/merged index components lacking OHLCV bars (`HDFC` in `NIFTY 50`, `DHFL` & `RELCAPITAL` in `NIFTY 100`). |
| `UNAVAILABLE` | **`3`** | Unconfigured broad historical index rosters (`NIFTY 200`, `NIFTY 500`, BSE `SENSEX`). Never reconstructed using current constituents. |

---

## 2. Empirical Date-Gated Constituent Counts (`get_index_members_pit`)

- `NIFTY 50 @ 2019-06-01`: **`23`** eligible securities in current DB subset (includes `YESBANK` removed Mar 2020 & `ZEEL` removed Sep 2020; excludes `ETERNAL` added Mar 2025).
- `NIFTY 50 @ 2026-06-01`: **`22`** eligible securities in current DB subset (includes `ETERNAL`; excludes `YESBANK`, `ZEEL`, `IDEA`, `HDFC`).
- `NIFTY 200` / `NIFTY 500` / `SENSEX` rosters: `0` active members returned (`UNAVAILABLE` explicitly blocks silent present-day backfill).
