# EXECUTION SIMULATOR AUDIT
## AegisQuant AI — Market Microstructure, Session & Transaction Cost Verification

**Audited Component**: `backend/app/paper_trading/simulator.py` (`ExecutionSimulator`, `ExecutionAssumptions`)

---

## 1. Explicit Configurable Assumptions

All microstructure parameters are exposed via environment configuration (`backend/app/core/config.py`) and never hidden or hardcoded arbitrarily inside strategy scripts:

| Parameter | Config Key | Default Value | Description |
|---|---|---:|---|
| Bid-Ask Spread | `SIM_SPREAD_BPS` | `3.0` bps | Half-spread (`1.5` bps) paid on entry/exit |
| Base Slippage | `SIM_BASE_SLIPPAGE_BPS` | `4.0` bps | Baseline execution latency & quote drift |
| Market Impact Coefficient | `SIM_IMPACT_COEFF_BPS` | `12.0` bps | Square-root impact coefficient scaled by $\sqrt{\text{qty} / V_{\text{bar}}}$ |
| Liquidity Participation Cap | `SIM_MAX_PARTICIPATION_RATE` | `0.05` (5%) | Maximum fraction of observed bar volume fillable in one slice |
| Session Enforcement | `SIM_ENFORCE_MARKET_SESSION` | `True` | Enforces NSE/BSE market hours (`09:15–15:30 IST`) & holiday calendar |

---

## 2. Effective Fill Price Formulation

Let $\text{participation} = \min\left(1.0,\ \frac{\text{fill\_qty}}{\max(1,\ V_{\text{bar}})}\right)$.

$$\text{impact\_bps} = \text{SIM\_IMPACT\_COEFF\_BPS} \times \sqrt{\text{participation}}$$

$$\text{slippage\_bps} = \text{SIM\_BASE\_SLIPPAGE\_BPS} + \frac{\text{SIM\_SPREAD\_BPS}}{2} + \text{impact\_bps}$$

- **`BUY` fill**: $P_{\text{fill}} = \min(P_{\text{limit}},\ P_{\text{ref}} \times (1 + \text{slippage\_bps} / 10000))$
- **`SELL` fill**: $P_{\text{fill}} = \max(0.05,\ \max(P_{\text{limit}},\ P_{\text{ref}} \times (1 - \text{slippage\_bps} / 10000)))$

Limit clamps guarantee simulated limit fills never violate user-specified limit boundaries.

---

## 3. Indian Statutory & Brokerage Fee Schedule (NSE Delivery)

Computed on gross fill value $V = P_{\text{fill}} \times Q_{\text{fill}}$:
1. **Brokerage**: $\min(\text{INR } 20.0,\ 0.03\% \times V)$
2. **STT (Securities Transaction Tax)**: `0.10%` on both BUY and SELL equity delivery
3. **NSE Exchange Transaction Fee**: `0.00325%`
4. **SEBI Turnover Fee**: `0.0001%`
5. **Stamp Duty**: `0.015%` on BUY orders only (`0` on SELL)
6. **GST**: `18.0%` applied to `(Brokerage + NSE Exchange Fee + SEBI Fee)`

All three subtotals (`brokerage_inr`, `statutory_charges_inr`, `total_charges_inr`) plus `spread_bps`, `impact_bps`, and `slippage_bps` are persisted per fill in `paper_executions`.

---

## 4. Failure Modes & Boundary Audit Results

Verified via automated unit and integration tests (`backend/tests/test_phase10_paper_trading.py`):
- **Exchange Holiday (`2026-01-26` Republic Day)**: Deterministically returns `REJECTED` with holiday reason.
- **After Hours (`18:00 IST`)**: Returns `OPEN` (`fill_quantity = 0`), preventing false fills.
- **Stale / Unavailable Data**: Immediately returns `REJECTED`.
- **Zero Bar Liquidity (`volume = 0`)**: Returns `FAILED` (`fill_quantity = 0`) with explicit illiquidity explanation.
- **Large Order Liquidity Constraint (`200` shares vs `1000` bar volume at `5%` cap)**: Fills `50` (`PARTIAL`), leaves `150` `OPEN`, and matches the remainder only when subsequent liquidity/sweep arrives.
- **Live Routing Guard**: `ALLOW_LIVE_EXECUTION` confirmed `False` across configuration, health endpoint, and UI headers.
