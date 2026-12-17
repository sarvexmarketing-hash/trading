# TRANSACTION COST ANALYSIS
## Indian Equity Segment Cost Attribution & Breakeven Edge Engine (`backend/app/quant/research/costs.py`)

---

## 1. Documented Indian Regulatory & Microstructure Fee Schedule

All costs are modeled explicitly per leg without hidden discounts:

| Component | `DELIVERY_STD` | `DELIVERY_ZERO_BROK` | `INTRADAY_MIS` | Basis / Tax Rule |
|---|---|---|---|---|
| **Brokerage** | `min(₹20, 0.03%)` | `₹0` | `min(₹20, 0.03%)` | Both legs |
| **STT** | `0.10%` Buy & `0.10%` Sell | `0.10%` Buy & `0.10%` Sell | `0%` Buy & `0.025%` Sell | Government Securities Transaction Tax |
| **NSE Exchange Txn** | `0.00325%` | `0.00325%` | `0.00325%` | Both legs |
| **SEBI Fee** | `0.0001%` | `0.0001%` | `0.0001%` | Both legs |
| **Stamp Duty** | `0.015%` Buy only | `0.015%` Buy only | `0.003%` Buy only | Indian Stamp Act |
| **GST** | `18%` on (Brok + Exch + SEBI) | `18%` on (Exch + SEBI) | `18%` on (Brok + Exch + SEBI) | Services Tax |
| **DP Charge** | `₹15.93` per Sell | `₹15.93` per Sell | `₹0` | CDSL/NSDL depository debit |

**Liquidity Slippage Tiers** (`half_spread + base_slip + impact_coeff * sqrt(participation=0.5%)`):
- `NIFTY 50`: spread `2.5 bps`, base `3.0 bps`, impact coeff `10.0 bps` -> **`9.92 bps` round-trip slippage**
- `NIFTY NEXT 50`: spread `4.0 bps`, base `4.0 bps`, impact coeff `14.0 bps` -> **`13.98 bps` RT slippage**
- `NIFTY MIDCAP`: spread `6.5 bps`, base `5.0 bps`, impact coeff `20.0 bps` -> **`19.32 bps` RT slippage**
- `SMALLCAP LIQUID`: spread `10.0 bps`, base `6.5 bps`, impact coeff `28.0 bps` -> **`26.96 bps` RT slippage**

---

## 2. Exact Breakeven Gross Edge Matrix (`₹150,000` Notional Order)

| Segment | Liquidity Tier | Statutory + Brok (bps) | Slippage RT (bps) | **Total Min Breakeven Edge** | Cost / RT (₹) | 1d Annual Cost Drag (100% Alloc) | 20d Annual Cost Drag |
|---|---|---:|---:|---:|---:|---:|---:|
| `DELIVERY_STD` | `NIFTY 50` | 26.50 bps | 9.92 bps | **36.41 bps** | ₹546.21 | **91.8%** | **4.6%** |
| `DELIVERY_STD` | `NIFTY NEXT 50` | 26.50 bps | 13.98 bps | **40.48 bps** | ₹607.19 | **102.0%** | **5.1%** |
| `DELIVERY_STD` | `NIFTY MIDCAP` | 26.50 bps | 19.32 bps | **45.83 bps** | ₹687.41 | **115.5%** | **5.8%** |
| `DELIVERY_STD` | `SMALLCAP LIQUID` | 26.50 bps | 26.96 bps | **53.46 bps** | ₹801.89 | **134.7%** | **6.7%** |
| `DELIVERY_ZERO_BROK` | `NIFTY 50` | 23.35 bps | 9.92 bps | **33.27 bps** | ₹499.01 | 83.8% | 4.2% |
| `DELIVERY_ZERO_BROK` | `SMALLCAP LIQUID` | 23.35 bps | 26.96 bps | **50.31 bps** | ₹754.69 | 126.8% | 6.3% |
| `INTRADAY_MIS` | `NIFTY 50` | 6.74 bps | 9.92 bps | **16.65 bps** | ₹249.78 | 42.0% | — |
| `INTRADAY_MIS` | `NIFTY MIDCAP` | 6.74 bps | 19.32 bps | **26.07 bps** | ₹390.98 | 65.7% | — |

---

## 3. Quantitative Implications

1. **Zero-Brokerage Delivery Only Saves `~3.14 bps`**: Switching from `DELIVERY_STD` (`36.41 bps`) to ₹0 brokerage (`33.27 bps`) leaves **91% of the friction intact**, because **`20 bps` Delivery STT + `1.5 bps` Stamp + `1.06 bps` DP + `9.9 bps` slippage** are unavoidable regulatory/market-impact costs.
2. **Turnover Math**: Any delivery strategy turning over capital every 1–3 days (`~252/2 = 126` round trips/year) requires **>46% to >102% gross annual alpha** simply to break even! Shifting holding periods to **15–20 trading days** compresses annual cost drag from `~91.8%` down to **`4.6%–5.8%`**, making positive net alpha statistically achievable when cross-sectional ML/momentum gross edge is `>10–25%/yr`.
