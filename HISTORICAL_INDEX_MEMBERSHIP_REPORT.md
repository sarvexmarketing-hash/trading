# HISTORICAL INDEX MEMBERSHIP REPORT (PHASE 15)

**Date:** 2026-12-15  
**Module:** [constituents.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/constituents.py) · Endpoint: `GET /api/v1/data-foundation/constituents`  
**Table:** `historical_index_memberships` (`75` total tracked membership intervals)

---

## 1. Index Verification Status Breakdown

Because no official NSE Indices Limited or BSE / Asia Index Pvt. Ltd. historical monthly/quarterly constituent archive has been licensed in this environment, **zero membership records are elevated to `POINT_IN_TIME_VERIFIED`**:

| Verification Status | Interval Count | Interpretation & Governance Guardrail |
| :--- | ---: | :--- |
| `POINT_IN_TIME_VERIFIED` | **`0`** | Requires official NSE Indices / BSE Indices historical addition & deletion files with publication date provenance. |
| `PARTIALLY_VERIFIED` | **`69`** | Bound to verified IPO listing and event transition dates across `NIFTY 50` (`26`), `NIFTY 50,NIFTY BANK` (`5`), `NIFTY NEXT 50` (`7`), `NIFTY BANK` (`6`), `NIFTY MIDCAP` (`5`), `NIFTY IT` (`5`), `SMALLCAP LIQUID` (`4`), `NIFTY PHARMA` (`3`), `NIFTY AUTO` (`3`), `NIFTY FMCG` (`3`), `NIFTY METAL` (`3`), `NIFTY 100` (`2`), `NIFTY 200` (`1`), `NIFTY 500` (`1`), `SENSEX` (`1`). Note: full historical rebalance timing prior to 2026 remains unverified without official index snapshots. |
| `SURVIVORSHIP_BIASED` | **`3`** | Removed/merged index constituents lacking historical OHLCV bars (`HDFC` in `NIFTY 50`, `DHFL` and `RELCAPITAL` in `NIFTY 100`). |
| `UNAVAILABLE` | **`3`** | Full broad constituent rosters (`NIFTY 200`, `NIFTY 500`, BSE `SENSEX`). Present-day rosters are explicitly blocked from historical backfill. |

---

## 2. Anti-Lookahead & Anti-Inference Enforcement

- Present-day index constituents are **never** back-projected onto historical backtest dates.
- `LicensedProviderAdapter.fetch_index_memberships` exposes the ingestion contract for NSE Indices / BSE Indices files with `effective_start`, `effective_end`, `source_publication_date`, and permanent `isin`.
- Until official constituent archives are ingested (`PIT_INDEX_CONSTITUENTS_UNLICENSED` blocker resolved), `SNAP-NSE-10Y-YAHOO-V1` remains `SURVIVORSHIP_BIASED` and `SNAP-NSE-BSE-LICENSED-V2` stays `BLOCKED_UNLICENSED`.
