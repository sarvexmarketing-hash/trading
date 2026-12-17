# SURVIVORSHIP BIAS & POINT-IN-TIME UNIVERSE AUDIT

**Classification:** `SURVIVORSHIP_BIASED_PARTIAL_PIT`  
**Audit Table:** `historical_constituents` (PostgreSQL)  
**Probe Script:** [backend/scripts/audit_phase12_survivorship.py](file:///Users/javedsayed/Downloads/trade/backend/scripts/audit_phase12_survivorship.py)  
**Data Provider Audited:** Yahoo Finance (`yahoo_finance_delayed`, `<symbol>.NS`)

---

## 1. Explicit Classification

> [!WARNING]
> **The 43-stock active NSE backtest universe IS SURVIVORSHIP-BIASED (`SURVIVORSHIP_BIASED_PARTIAL_PIT`).**  
> Public Yahoo Finance endpoints do not provide historical OHLCV for delisted insolvency failures or pre-merger legacy tickers across 2016–2026. Any claim that Phase 11 or Phase 12 backtests represent an unbiased point-in-time historical NSE universe would be statistically invalid.

---

## 2. Empirical Yahoo Finance Historical Constituent Probe (`17` Corporate Events)

Every symbol below was queried live against `yfinance` (`period="10y"`, `interval="1d"`, `auto_adjust=False`):

| Symbol | Corporate / Index Status | Index Context | Successor / Alias | Vendor Data Available? | Bars Returned | First..Last Bar | Impact / Integrity Finding |
| :--- | :--- | :--- | :--- | :--- | ---: | :--- | :--- |
| `DHFL` | `DELISTED` | NIFTY NEXT 50 / MIDCAP | — | **NO** | `0` | `None` | IBC insolvency wipeout (Jun 2021) completely absent |
| `RELCAPITAL` | `DELISTED` | NIFTY NEXT 50 / MIDCAP | — | **NO** | `0` | `None` | IBC equity extinguishment (Feb 2024) absent |
| `RCOM` | `DELISTED` | NIFTY 50 / MIDCAP | — | YES (stale/suspended tail) | `2471` | `2016-12-14..2026-12-14` | Shows phantom flat bars past 2020 suspension |
| `JETAIRWAYS` | `DELISTED` | NIFTY MIDCAP 100 | — | YES (stale/suspended tail) | `2470` | `2016-12-14..2026-12-11` | Liquidation Nov 2024; zero/flat tail requires PIT cutoff |
| `YESBANK` | `ACTIVE` (demoted) | NIFTY 50 (removed Mar 2020) | `NIFTY NEXT 50` | YES | `2471` | `2016-12-14..2026-12-14` | Excluded from current NIFTY 50 snapshot |
| `ZEEL` | `ACTIVE` (demoted) | NIFTY 50 (removed Sep 2020) | — | YES | `2471` | `2016-12-14..2026-12-14` | Excluded from current NIFTY 50 snapshot |
| `IDEA` | `ACTIVE` (demoted) | NIFTY 50 (removed Sep 2018) | — | YES | `2471` | `2016-12-14..2026-12-14` | Excluded from current NIFTY 50 snapshot |
| `HDFC` | `MERGED` | NIFTY 50 (merged Jul 2023) | `HDFCBANK` | **NO** | `0` | `None` | Pre-merger `~6.5y` mega-cap absent under legacy ticker |
| `LTI` | `MERGED` | NIFTY NEXT 50 | `LTIM` | **NO** | `0` | `None` | Merged into `LTIM` Nov 2022; legacy ticker dead |
| `MINDTREE` | `MERGED` | NIFTY MIDCAP 100 | `LTIM` | **NO** | `0` | `None` | Merged into `LTIM` Nov 2022; pre-merger history lost |
| `INFRATEL` | `MERGED` | NIFTY 50 | `INDUSTOWER` | **NO** | `0` | `None` | Merged Nov 2020 -> `INDUSTOWER` |
| `PVR` | `MERGED` | NIFTY MIDCAP | `PVRINOX` | **NO** | `0` | `None` | Merged Feb 2023 -> `PVRINOX` |
| `CADILAHC` | `RENAMED` | NIFTY NEXT 50 | `ZYDUSLIFE` | **NO** | `0` | `None` | Legacy ticker `CADILAHC` 404 |
| `MOTHERSUMI` | `DEMERGED` | NIFTY NEXT 50 | `MOTHERSON` | **NO** | `0` | `None` | Pre-demerger ticker `MOTHERSUMI` 404 |
| `IBULHSGFIN` | `RENAMED` | NIFTY 50 (removed 2019) | `SAMMAANCAP` | **NO** | `0` | `None` | Legacy symbol removed from feed |
| `TATAMOTORS` | `DEMERGED` | NIFTY 50 | `TMPV` | **NO** | `0` | `None` | Ticker demerger transition leaves gap in active map |
| `ZOMATO` | `RENAMED` | NIFTY 50 (added Mar 2025) | `ETERNAL` | **NO** | `0` | `None` | Post-rename history mapped under `ETERNAL` (`1332` bars) |

---

## 3. Active Universe History Truncation Audit (`43` DB Equities)

Most active stocks have full 10-year coverage (`2,467` bars from `2016-12-19` to `2026-12-11`), except late listings / corporate actions inside the window:

- **`ETERNAL` (`ZOMATO`)**: `1,332` bars (`2021-07-23` → `2026-12-11`) — `<2000` bars (post-IPO inclusion bias in OOS!).
- **`KPITTECH`**: `1,890` bars (`2019-04-22` → `2026-12-11`) — `<2000` bars (post-demerger listing).
- **`HAL`**: `2,149` bars (`2018-04-02` → `2026-12-11`).
- **`DIXON`**: `2,281` bars (`2017-09-18` → `2026-12-11`).
- **`CDSL`**: `2,335` bars (`2017-06-30` → `2026-12-11`).
- **`BSE`**: `2,434` bars (`2017-02-03` → `2026-12-11`).

**Point-in-Time Impact on Results:**  
`BSE` (`2017-02-03` IPO), `HAL` (`2018-04-02` IPO), `DIXON` (`2017-09-18` IPO), and `ETERNAL` (`2021-07-23` IPO) are present in the active backtest roster precisely because they grew large enough by 2025–2026 to enter NIFTY indices or popular mid-cap lists, whereas contemporaneous peers from 2017–2021 that defaulted (`DHFL`, `RELCAPITAL`, `JETAIRWAYS`) or stagnated (`YESBANK`, `IDEA`, `ZEEL`) were excluded or unfetchable. On `momentum_continuation`, just `BSE` + `ETERNAL` + `HAL` + `DIXON` together generated **₹583,253** (`64.6%` of total OOS net profit).

---

## 4. Point-in-Time Remediation Roadmap (Required Before True PIT Validation)

1. Subscribe to / ingest licensed NSE **Bhavcopy + Corporate Action + Index Constituent History Archive** (2015–present) with ISIN-level stitching (stitching `HDFC` -> `HDFCBANK`, `LTI`/`MINDTREE` -> `LTIM`, `CADILAHC` -> `ZYDUSLIFE`, `ZOMATO` -> `ETERNAL`) and retaining dead ISINs through their final delisting/suspension date (`effective_to` enforced via `apply_point_in_time_gate()`).
2. Filter eligible trading symbols dynamically on date `t` strictly using NSE's published monthly/quarterly index rebalance roster active **prior to `t`**, rather than today's retrospective ticker table.
