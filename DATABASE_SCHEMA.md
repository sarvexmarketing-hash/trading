# Database Schema

AegisQuant AI uses 20 normalized SQLAlchemy ORM tables targeting **PostgreSQL 16** with optional **TimescaleDB** hypertables and retention policies (`app/db/models.py` & `app/db/timescale.py`).

## Entity Overview

| Table | Primary Key | Purpose |
|---|---|---|
| `users` | `id (UUID)` | Authenticated platform users with `bcrypt` hashes and RBAC `role` |
| `exchanges` | `id (INT)` | Exchange metadata (`NSE`, `BSE`, extensible to `NASDAQ`, `CRYPTO`) |
| `stocks` | `id (INT)` | Equities and indices (`symbol`, `exchange_id`, `sector`, `isin`, `index_membership`) |
| `historical_candles` | `(stock_id, timeframe, timestamp)` | OHLCV + VWAP + `adjusted_close` + `data_source` (TimescaleDB hypertable) |
| `market_snapshots` | `id (UUID)` | Latest reference price, change %, `market_status`, `data_freshness` |
| `technical_indicators` | `(stock_id, timeframe, timestamp)` | Persisted SMA/EMA/RSI/MACD/BB/ATR/OBV/VWAP/S&R (TimescaleDB hypertable) |
| `news_articles` | `id (UUID)` | Financial news headlines, source, `published_at`, `data_label` |
| `sentiment_scores` | `id (UUID)` | FinBERT/lexicon `positive_prob`, `negative_prob`, `neutral_prob`, `net_score`, `impact_score` |
| `ml_models` | `id (INT)` | Model family registry (`xgboost`, `lstm`, `transformer`, `baseline`, `ensemble`) |
| `model_versions` | `id (UUID)` | Versioned artifacts, MLflow run ID, `validation_metrics`, `oos_metrics`, `drift_metrics`, `beats_baseline` |
| `predictions` | `id (UUID)` | Horizon forecasts, calibrated `prob_up`, intervals, `is_matured`, realized outcome fields |
| `trading_signals` | `id (UUID)` | 5-tier signals, entry zone, SL, T1/T2, R:R, `risk_approved`, `risk_rejection_reason` |
| `backtest_runs` | `id (UUID)` | Walk-forward simulation summary metrics & equity curve JSON |
| `backtest_trades` | `id (UUID)` | Trade-by-trade entry/exit timestamps, gross P&L, Indian charges, slippage, net P&L |
| `portfolios` | `id (UUID)` | Simulated paper trading accounts (`cash_balance`, `realized_pnl`, `is_paper=true`) |
| `paper_orders` | `id (UUID)` | Simulated MARKET/LIMIT orders with fill price or risk rejection reason |
| `paper_positions` | `id (UUID)` | Active simulated holdings (`quantity`, `avg_entry_price`, `stop_loss`, `target_price`) |
| `transactions` | `id (UUID)` | Immutable paper ledger entries (`gross_amount`, `charges`, `net_amount`, `realized_pnl`) |
| `risk_settings` | `id (UUID)` | Per-user hard risk thresholds & `circuit_breaker_active` |
| `audit_logs` | `id (UUID)` | Security, login, order, and risk-policy mutation audit trail |

## Time-Series Optimization & Retention

- `historical_candles` and `technical_indicators` enforce uniqueness at the primary-key level (`(stock_id, timeframe, timestamp)`), preventing duplicate records natively.
- When `TIMESCALEDB_ENABLED=true` and the `timescaledb` extension is available, `setup_timescaledb()` converts `historical_candles` and `technical_indicators` into hypertables partitioned on `timestamp` and attaches a 5-year retention policy.
