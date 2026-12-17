# STRATEGY ROBUSTNESS, ABLATION & STRESS TEST REPORT (PHASE 12)

**Engine:** `phase12_causal_v1` | **OOS Window:** `2022-12-13` → `2026-12-11` (`987` trading bars) | **Initial Capital:** ₹1,000,000  
**Results Source:** `/tmp/phase12_validation_results.json` & PostgreSQL `strategy_research_runs`

---

## 1. Momentum Concentration & Outlier Ablations (Strict Causal Engine)

Baseline causal `momentum_continuation` (`+95.59%`, `354` trades, Sharpe `0.95`, MaxDD `23.83%`, `p=0.009`) depends overwhelmingly on three extraordinary multi-bagger/rerating stocks: `BSE` (**₹439,414**, `48.68%` of net profit), `SUZLON` (**₹298,620**, `33.08%`), and `MCX` (**₹47,328**, `5.24%`).

| Ablation Cohort | Symbols | Trades | Net Return % | CAGR % | MaxDD % | Sharpe | Sortino | PF | Expectancy/Trade | 95% Bootstrap CI | `p`-val | Verdict |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | ---: | :--- |
| `momentum_baseline_causal` | `43` | `354` | `+95.59%` | `18.68%` | `23.83%` | `0.95` | `1.40` | `1.39` | `+1.081%` | `[+0.200%, +2.044%]` | `0.009` | `Research only` |
| `momentum_excl_BSE` (= excl best) | `42` | `347` | `+58.62%` | `12.50%` | `26.54%` | `0.73` | `1.06` | `1.28` | `+0.766%` | `[-0.041%, +1.678%]` | `0.0305` | Fails positive CI lower bound |
| `momentum_excl_SUZLON` | `42` | `351` | `+70.96%` | `14.68%` | `19.83%` | `0.81` | `1.19` | `1.32` | `+0.875%` | `[+0.025%, +1.766%]` | `0.021` | `Research only` |
| `momentum_excl_MCX` | `42` | `355` | `+94.26%` | `18.48%` | `27.10%` | `0.97` | `1.44` | `1.40` | `+1.070%` | `[+0.215%, +1.956%]` | `0.006` | MaxDD worsens to `27.10%` |
| **`momentum_excl_BSE_SUZLON_MCX`** | `40` | `346` | **`+8.55%`** | `2.12%` | **`31.07%`** | **`0.21`** | `0.30` | `1.08` | `+0.217%` | **`[-0.478%, +0.981%]`** | **`0.2765`** | **Edge disappears (loses to NIFTY50 by 30.75 pp)** |
| `momentum_large_cap_nifty50` | `27` | `326` | `+31.18%` | `7.17%` | `25.26%` | `0.57` | `0.86` | `1.21` | `+0.462%` | `[-0.159%, +1.107%]` | `0.0765` | Underperforms `NIFTY50` (`+39.30%`) |
| `momentum_next50_only` | `7` | `123` | `+15.56%` | `3.76%` | `21.62%` | `0.46` | `0.58` | `1.24` | `+0.658%` | `[-0.690%, +2.139%]` | `0.161` | Insignificant |
| `momentum_midcap_only` | `5` | `127` | `+31.50%` | `7.24%` | `19.11%` | `0.79` | `1.07` | `1.45` | `+1.192%` | `[-0.196%, +2.628%]` | `0.053` | Borderline, small symbol sample (`5`) |
| `momentum_smallcap_only` | `4` | `76` | `+47.97%` | `10.52%` | `9.93%` | `1.08` | `1.59` | `1.75` | `+2.659%` | `[+0.090%, +5.373%]` | `0.021` | Driven by `BSE`/`SUZLON`/`MCX`/`CDSL` survivors |

---

## 2. Sector-Wise Breakdown (Causal Momentum)

| Sector Cohort | Symbols | Trades | Net Return % | Sharpe | MaxDD % | `p`-val | Notes |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `SECTOR_FINANCIAL SERVICES` | `5` | `124` | `+99.56%` | `1.51` | `12.96%` | `0.000` | Driven heavily by capital-market beta (`BSE`, `CDSL`, `MCX`, `BAJFINANCE`, `CHOLAFIN`) in 2023–24 cycle |
| `SECTOR_ENERGY` | `5` | `108` | `+22.77%` | `0.61` | `21.14%` | `0.119` | `SUZLON`-dependent; `p > 0.10` |
| `SECTOR_BANKING` | `6` | `110` | `+3.52%` | `0.16` | `9.58%` | `0.3945` | Flat; severely lags `NIFTYBANK` B&H (`+46.89%`) |
| `SECTOR_IT` | `5` | `105` | `+3.52%` | `0.14` | `18.78%` | `0.3615` | Flat / noisy (`p=0.3615`) |
| `SECTOR_PHARMA` | `3` | `37` | `+2.81%` | `0.26` | `8.12%` | `0.3095` | Flat |
| `SECTOR_AUTOMOBILE` | `3` | `54` | `+2.64%` | `0.18` | `9.48%` | `0.3705` | Flat |
| `SECTOR_FMCG` | `3` | `45` | `-3.92%` | `-0.24` | `12.70%` | `0.681` | `Invalidated` |
| `SECTOR_METALS` | `3` | `59` | `-6.78%` | `-0.33` | `9.72%` | `0.734` | `Invalidated` |

Seven out of eight sectors show zero statistically significant alpha (`p > 0.11` to `0.73`) — only capital-markets-heavy `Financial Services` (`BSE`, `MCX`, `CDSL`) delivered positive results during the 2023–2024 market-infrastructure boom.

---

## 3. Chronological Fold Stability (`F1`–`F4`)

| Fold | Dates | NIFTY 50 Passive | Momentum Net % | Momentum Sharpe | Momentum MaxDD % | Trades | Win Rate % | `p`-val |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `F1` | `2022-12-13`..`2023-12-11` | `+12.84%` | **`+76.88%`** | `2.98` | `21.37%` | `82` | `51.22%` | `0.001` |
| `F2` | `2023-12-12`..`2024-12-11` | `+17.87%` | `+27.96%` | `1.22` | `10.85%` | `81` | `43.21%` | `0.125` |
| `F3` | `2024-12-12`..`2025-12-08` | `+5.75%` | **`-0.94%`** | `0.03` | `16.05%` | `88` | `44.32%` | `0.4895` |
| `F4` | `2025-12-09`..`2026-12-11` | `+0.32%` | **`-7.71%`** | `-0.33` | `22.10%` | `91` | `34.07%` | `0.772` |

- **Excl Best Fold (`F1`)**: Across the entire **3-year window `2023-12-12..2026-12-11`** (`272` trades), total remaining net P&L is **₹289,566.28**, mean trade return is `+0.431%`, 95% bootstrap CI is **`[-0.483%, +1.361%]`**, and **`p = 0.185`**. Momentum has **lost money or stayed flat for two consecutive years (`F3` & `F4`)**.

---

## 4. Execution & Liquidity Stress Tests

### A. `momentum_continuation` (`354` trades)

| Stress Scenario | Gross % | Net % | Sharpe | MaxDD % | Slippage (INR) | Total Costs (INR) | Gap SL Extra Loss (INR) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `NO_GAP_STOP_CONTROL_LEGACY_GAP` | `161.69%` | `118.09%` | `1.10` | `20.35%` | `₹187,612` | `₹307,503` | `₹0` (gap stops off) |
| `BASE_1_0X` (causal default) | `137.28%` | `95.59%` | `0.95` | `23.83%` | `₹177,643` | `₹292,484` | `₹194,703` (`32` events) |
| `LOW_PARTICIPATION_1_5PCT` | `137.28%` | `95.59%` | `0.95` | `23.83%` | `₹177,643` | `₹292,484` | `0` partial fills at ₹1M AUM |
| `SLIP_1_5X` | `136.35%` | `89.72%` | `0.91` | `24.61%` | `₹229,625` | `₹287,859` | `₹191,488` |
| `SLIP_2_0X` | `132.14%` | `81.32%` | `0.85` | `25.32%` | `₹276,297` | `₹280,182` | `₹185,524` |
| `WIDE_SPREAD_2_5X` (1.5x slip) | `131.80%` | `77.45%` | `0.82` | `25.97%` | `₹313,122` | `₹277,312` | `₹183,210` |
| `COMBINED_LOW_LIQ_STRESS` | `130.63%` | `71.83%` | `0.78` | `26.75%` | `₹360,219` | `₹272,800` | `₹180,184` |
| `SLIP_3_0X` | `130.42%` | **`70.66%`** | **`0.77`** | `26.89%` | `₹370,546` | `₹271,895` | `₹179,013` |

### B. `longer_horizon_swing` (`398` trades)

| Stress Scenario | Gross % | Net % | Sharpe | MaxDD % | Slippage (INR) | Total Costs (INR) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `NO_GAP_STOP_CONTROL_LEGACY_GAP` | `65.35%` | `27.95%` | `0.44` | `24.17%` | `₹128,228` | `₹249,455` |
| `BASE_1_0X` | `55.92%` | `19.37%` | `0.34` | `28.07%` | `₹125,045` | `₹243,874` |
| `SLIP_1_5X` | `55.28%` | `15.27%` | `0.29` | `29.44%` | `₹163,176` | `₹239,973` |
| `SLIP_2_0X` | `55.12%` | `11.79%` | `0.25` | `30.82%` | `₹199,657` | `₹236,545` |
| `WIDE_SPREAD_2_5X` | `54.54%` | `9.26%` | `0.22` | `31.90%` | `₹221,232` | `₹234,250` |
| `COMBINED_LOW_LIQ_STRESS` | `53.33%` | `5.09%` | `0.16` | `33.87%` | `₹254,953` | `₹229,839` |
| `SLIP_3_0X` | `53.16%` | **`+3.76%`** | **`0.14`** | **`34.36%`** | `₹267,828` | `₹228,420` |

**Cost Break-Even Conclusion:** Under combined low-liquidity stress, `longer_horizon_swing` loses almost all net edge (`+5.09%`, Sharpe `0.16`, `MaxDD 33.87%`) while consuming ₹484.8k in combined friction (`₹229.8k` statutory/brokerage + `₹255.0k` slippage). On `momentum_continuation`, headline resilience at `3.0x` slippage (`+70.66%`) is an artifact of the two/three survivorship outliers (`BSE` + `SUZLON`); once stripped of those 3 stocks, even `1.0x` base slippage renders the strategy near break-even (`+8.55%`), and `1.5x–2.0x` pushes ex-top-3 momentum negative.

---

## 5. Final 4-Tier Strategy Classification Table

| Strategy | Classification | Evidence Summary |
| :--- | :--- | :--- |
| `momentum_continuation` | **`Research only`** | Fails MaxDD (`23.83% > 18%`), Excl-Top3 collapse (`+8.55%`, `p=0.2765`), Excl-F1 decay (`p=0.185`), loses to `EW_UNIVERSE` (`+133.44%`). Do **not** deploy without PIT universe + cross-regime stabilization. |
| `sector_relative_strength` | **`Research only`** | `+69.18%`, Sharpe `0.80`, MaxDD `22.38%`, `41` gap stops (`₹233.6k`), `₹363k` statutory costs; fails Sharpe `>=0.90` & MaxDD `<=18%`. |
| `multi_timeframe_confirmation` | **`Research only`** | `+59.22%`, Sharpe `0.82`, MaxDD `20.97%`, `p=0.017`; best drawdown-adjusted non-ML contender after momentum, still below promotion bar (`MaxDD > 18%`, lags `EW_UNIVERSE`). |
| `trend_following` | **`Research only`** | `+49.48%`, Sharpe `0.77`, MaxDD `26.97%`, CI `[-0.087%, +1.722%]` (`p=0.044`). |
| `vol_contraction_expansion` | **`Research only`** | `+33.00%`, Sharpe `0.54`, MaxDD `29.16%`, `p=0.118`; trails `NIFTY50` (`+39.30%`). |
| `longer_horizon_swing` | **`Research only`** | Demoted from P11 `PAPER_CANDIDATE`: `+19.37%`, Sharpe `0.34`, MaxDD `28.07%`, `p=0.175`, negative in `3/4` folds (`F2–F4`). |
| `mean_reversion` | **`Invalidated`** | `-10.21%` net, Sharpe `-0.34`, PF `0.79`, `p=0.8215`. |
| `breakout_confirmation` | **`Invalidated`** | `-21.70%` net, Sharpe `-0.33`, MaxDD `45.94%`, `p=0.7665`. |
