# REST API Documentation

Base URL: `/api/v1` (Interactive OpenAPI/Swagger available at `/docs`).

## Authentication
- `POST /api/v1/auth/register` — Register user, initialize paper portfolio & default risk policy, return JWT.
- `POST /api/v1/auth/login` — Verify bcrypt password, audit log login, return JWT.
- `GET /api/v1/auth/me` — Return authenticated user profile (requires `Bearer` token).

## Market Data & Stocks
- `GET /api/v1/market/overview` — Indices (`NIFTY50`, `SENSEX`, `NIFTYBANK`, `NIFTYMIDCAP100`, `NIFTYIT`), market status, data freshness, NIFTY 90-day series, sector performance, top gainers/losers, recent signals, matured prediction accuracy, news highlights, upcoming holidays.
- `GET /api/v1/stocks` — Filterable list (`exchange`, `sector`, `instrument_type`, `search`).
- `GET /api/v1/stocks/{symbol}` — Detailed metadata and latest market snapshot.
- `GET /api/v1/stocks/{symbol}/candles?timeframe=1d&limit=250` — Validated OHLCV + indicator overlays (`1m`, `5m`, `15m`, `30m`, `1h`, `1d`, `1wk`).
- `GET /api/v1/stocks/{symbol}/indicators?timeframe=1d` — Latest causal trend, momentum, volatility, volume, and S/R summary.

## AI Predictions & Signals
- `GET /api/v1/predictions/market?horizon=1d&limit=15` — Latest market-wide calibrated predictions.
- `GET /api/v1/predictions/{symbol}?horizon=1d` — On-demand multi-model ensemble prediction with component outputs, regime, top feature drivers, explanation, and historical prediction log.
- `GET /api/v1/signals?horizon=1d` — Risk-gated trading signals with entry zones, ATR stop losses, targets, R:R, and explanations.
- `POST /api/v1/signals/generate/{symbol}?horizon=1d` — Compute and persist a new signal for a symbol.

## Backtesting (JWT Required for Execution)
- `GET /api/v1/backtests` — List historical backtest runs.
- `GET /api/v1/backtests/{run_id}` — Detailed run including trade-by-trade ledger.
- `POST /api/v1/backtests/run` — Execute a walk-forward backtest (`technical`, `xgboost`, `lstm`, `ensemble`).

## Portfolio & Paper Trading (JWT Required)
- `GET /api/v1/portfolio` — Paper cash, invested market value, total equity, realized & unrealized P&L, positions.
- `POST /api/v1/paper-trading/orders` — Submit simulated `BUY`/`SELL` `MARKET`/`LIMIT` order (validated by `RiskEngine`).
- `GET /api/v1/paper-trading/orders` — Simulated order blotter.
- `GET /api/v1/paper-trading/transactions` — Transaction ledger with Indian charges breakdown.

## News, Models & Risk
- `GET /api/v1/news?symbol=...` — FinBERT-scored news timeline, most positive/negative stocks, high-impact news, sector sentiment.
- `GET /api/v1/models/performance` — Validation vs OOS metrics, baseline comparison, PSI drift, matured vs pending prediction tracking.
- `POST /api/v1/models/evaluate-maturity` — Grade matured predictions against realized candle closes.
- `GET /api/v1/risk/analytics` — Portfolio exposure, drawdown, sector concentration, circuit breaker state (JWT).
- `GET /api/v1/settings/risk` & `PUT /api/v1/settings/risk` — View and update hard risk policy thresholds (JWT).
