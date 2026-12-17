# INDEPENDENT VALIDATION & ATTRIBUTION REPORT (PHASE 13)

**Module:** [independent_validation.py](file:///Users/javedsayed/Downloads/trade/backend/app/quant/governance/independent_validation.py)  
**Robustness Lab:** [robustness_lab.py](file:///Users/javedsayed/Downloads/trade/backend/app/quant/governance/robustness_lab.py)  
**Test Window:** `2022-12-13` → `2026-12-11` (`987` OOS trading bars, ₹1,000,000 Initial Capital, zero test-period tuning)

---

## 1. Verified Facts

- `independent_validation.py` has **zero dependency** on signal scoring or walk-forward selectors (`strategies.py`). It evaluates persisted trade ledgers, full daily equity series, multi-trial return matrices, and identical-date benchmarks.
- Statistical methods applied identically across all `8` governed Phase 13 manifests:
  - Minimum sample check (`trades >= 30`, `bars >= 252`).
  - Circular Moving-Block Bootstrap CI (`block_size=5`, `n_boot=1500`, `seed=42`) correcting for serial dependence across multi-day positions.
  - Bailey & López de Prado (2014) **Deflated Sharpe Ratio (DSR)** across `N=27` parameter trials using empirical skewness, kurtosis, and observed trial Sharpe variance.
  - Bailey et al. (2016) **CSCV Probability of Backtest Overfitting (PBO)** (`S=8` chronological slices, `70` symmetric IS/OOS splits) across `(holding_days, atr_stop_mult)` OOS parameter curves.
  - Six-dimension attribution: security, sector, exit reason, market regime, brokerage/statutory drag, slippage drag.

---

## 2. Measured Results

### A. Identical-Date Benchmark Table (`2022-12-13` → `2026-12-11`)

| Benchmark | Bars | Net Return % | CAGR % | Ann Vol % | Sharpe | Sortino | MaxDD % | DD Duration | Calmar |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `NIFTYPHARMA` | `986` | `+136.17%` | `24.53%` | `15.56%` | `1.58` | `2.08` | `16.69%` | `384` bars | `1.47` |
| `EW_UNIVERSE` (43 stocks) | `987` | **`+133.44%`** | `24.17%` | `15.20%` | **`1.50`** | `2.02` | `16.33%` | `254` bars | **`1.48`** |
| `NIFTYAUTO` | `980` | `+121.95%` | `22.74%` | `18.67%` | `1.20` | `1.65` | `28.23%` | `285` bars | `0.81` |
| `NIFTYMIDCAP100` | `982` | **`+100.57%`** | `19.62%` | `16.92%` | `1.13` | `1.39` | `20.31%` | `269` bars | `0.97` |
| `NIFTYMETAL` | `980` | `+73.20%` | `15.17%` | `22.79%` | `0.71` | `0.94` | `23.70%` | `247` bars | `0.64` |
| `NIFTYNEXT50` | `987` | `+68.32%` | `14.21%` | `17.50%` | `0.85` | `1.07` | `26.67%` | `543` bars | `0.53` |
| `NIFTY500` (`^CRSLDX`) | `977` | **`+52.33%`** | `11.46%` | `13.48%` | `0.86` | `1.11` | `18.84%` | `542` bars | `0.61` |
| `NIFTYBANK` | `985` | `+46.89%` | `10.34%` | `15.72%` | `0.71` | `0.96` | `18.32%` | `180` bars | `0.56` |
| `NIFTY50` | `986` | **`+39.30%`** | `8.84%` | `12.86%` | `0.72` | `1.03` | `15.77%` | `314` bars | `0.56` |
| `NIFTYIT` | `987` | `+16.39%` | `3.95%` | `21.14%` | `0.29` | `0.38` | `43.97%` | `491` bars | `0.09` |
| `NIFTYFMCG` | `980` | `+6.51%` | `1.63%` | `14.18%` | `0.19` | `0.26` | `35.63%` | `545` bars | `0.05` |
| `CASH_ZERO_RETURN` | `987` | `0.00%` | `0.00%` | `0.00%` | `0.00` | `0.00` | `0.00%` | `0` bars | `0.00` |

### B. Independent Strategy Validation & Multiple-Testing Metrics

| Strategy | Excess vs `NIFTY50` | Excess vs `EW_UNIV` | Block CI (`b=5`) `[low, high]` (`p`) | DSR Prob (`N=27`) | CSCV PBO | `+1d` Delayed Exec Net (`Sharpe`) | Excl Best Year (`Remaining INR`) |
| :--- | ---: | ---: | :--- | ---: | ---: | :--- | :--- |
| `momentum_continuation` | `+56.29%` | `-37.85%` | `[+0.072%, +2.265%]` (`0.020`) | `0.9417` | **`0.9429`** | `+94.29%` (`1.00`) | Excl `2023`: `₹189,528` (`270` tr) |
| `sector_relative_strength` | `+29.88%` | `-64.26%` | `[-0.104%, +1.542%]` (`0.049`) | `0.9159` | **`0.9571`** | `+77.62%` (`0.91`) | Excl `2023`: `₹51,438` (`358` tr) |
| `multi_timeframe_confirmation` | `+19.92%` | `-74.22%` | `[-0.230%, +2.122%]` (`0.053`) | `0.8579` | `0.6714` | **`+13.60%` (`0.29`)** | Excl `2024`: `₹131,262` (`222` tr) |
| `trend_following` | `+10.18%` | `-83.96%` | `[-0.324%, +1.873%]` (`0.079`) | `0.8128` | `0.5571` | `+43.67%` (`0.73`) | Excl `2024`: `₹43,453` (`211` tr) |
| `vol_contraction_expansion` | `-6.30%` | `-100.44%` | `[-0.500%, +1.573%]` (`0.189`) | `0.5698` | `0.3143` | `+36.40%` (`0.61`) | Excl `2023`: **`-₹74,096`** (`256` tr) |
| `longer_horizon_swing` | `-19.93%` | `-114.07%` | `[-0.511%, +1.241%]` (`0.218`) | `0.4767` | **`0.9000`** | `+31.93%` (`0.49`) | Excl `2023`: **`-₹220,740`** (`305` tr) |
| `mean_reversion` | `-49.51%` | `-143.65%` | `[-1.991%, +0.882%]` (`0.765`) | `0.1283` | `0.7857` | `-17.14%` (`-0.63`) | Excl `2023`: **`-₹171,241`** (`79` tr) |
| `breakout_confirmation` | `-61.00%` | `-155.14%` | `[-1.082%, +0.613%]` (`0.718`) | `0.0153` | `0.0286` | `+12.04%` (`0.27`) | Excl `2023`: **`-₹483,487`** (`274` tr) |

---

## 3. Incomplete Evidence

- **True Inner-WF Trial Return Matrices**: Full daily equity curves were persisted for `6`–`9` neighboring `(holding_days, atr_stop_mult)` configs during Phase 13 CSCV computation rather than all `27` (exit-mode cross-variations would increase matrix width from `6–9` to `27` columns).
- **Cash/T-Bill Yield**: `CASH_ZERO_RETURN` models conservative `0%` nominal yield on uninvested cash; India overnight MIBOR/T-bill return is excluded rather than assumed.

---

## 4. Assumptions

- DSR uses `n_trials=27` per strategy (exact inner WF grid size). When a future experiment lacks `>=4` trial Sharpes or `>=30` daily bars, DSR and CSCV PBO report `UNAVAILABLE` cleanly (`test_benchmark_alignment_costs_concentration_and_bootstrap_reproducibility` verified).

---

## 5. Known Limitations

1. **Block Bootstrap Downgrades Significance**: Moving from IID bootstrap to `block_size=5` pushes `sector_relative_strength` (`p=0.0487`, CI low `-0.104%`), `multi_timeframe_confirmation` (`p=0.0533`), and `trend_following` (`p=0.0793`) out of `95%` statistical confidence.
2. **Severe CSCV Overfitting Probability (`PBO`)**: `momentum_continuation` (`0.9429`), `sector_relative_strength` (`0.9571`), and `longer_horizon_swing` (`0.9000`) exhibit very high CSCV overfitting probability driven by sharp regime/time degradation between `2023` (`F1`) and `2025–2026` (`F3–F4`).
3. **Top-3 Concentration >59% Across ALL 8 Strategies**: Even `multi_timeframe_confirmation` has `59.52%` top-3 profit concentration and loses `77%` of its net return under `+1` bar execution delay (`+59.22% -> +13.60%`).

---

## 6. Recommendations

- Reject claims of genuine out-of-sample alpha on `longer_horizon_swing`, `breakout_confirmation`, `mean_reversion`, and `vol_contraction_expansion`.
- Retain `momentum_continuation`, `sector_relative_strength`, `multi_timeframe_confirmation`, and `trend_following` strictly in **`RESEARCH`**, targeting turnover-amortizing regime-switching and multi-asset PIT diversification before re-validation.
