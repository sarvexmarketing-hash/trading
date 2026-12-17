# System Architecture

AegisQuant AI uses a strict modular separation between presentation, API orchestration, market data ingestion, quantitative feature engineering, ML inference, independent risk enforcement, backtesting, and simulated execution.

```
┌─────────────────────────────────────────────────────────────────────────┐
│                       Next.js 16 Institutional UI                       │
│  Overview │ Scanner │ Predictions │ Stock Analysis │ Signals │ Portfolio│
│  Paper Trading │ Backtesting │ News │ Models │ Risk │ Settings          │
└──────────────────────────────────┬──────────────────────────────────────┘
                                   │ HTTPS / JWT REST (/api/v1)
┌──────────────────────────────────▼──────────────────────────────────────┐
│                         FastAPI Application                             │
│  CORS │ Sliding-Window Rate Limiter │ Bcrypt+JWT RBAC │ Audit Logging   │
├───────────────┬──────────────────┬──────────────────┬───────────────────┤
│ Market Data   │ Technical & ML   │ Signal & Risk    │ Simulation & News │
│ Engine        │ Pipeline         │ Engines          │                   │
│ - Demo        │ - Causal Inds    │ - 5-tier Signals │ - Walk-forward    │
│ - Yahoo Delay │ - XGBoost + LGBM │ - Hard Risk Veto │   Backtester      │
│ - NSE CSV     │ - PyTorch GRU    │ - ATR Stops      │ - Paper Trading   │
│ - Calendar    │ - Transformer    │ - Circuit Breaker│ - FinBERT News    │
│ - Validator   │ - ARIMA Baseline │                  │                   │
└───────┬───────┴─────────┬────────┴────────┬─────────┴─────────┬─────────┘
        │                 │                 │                   │
┌───────▼─────────────────▼─────────────────▼───────────────────▼─────────┐
│  PostgreSQL 16 + TimescaleDB │ Redis Cache & Celery Workers │ MLflow    │
└─────────────────────────────────────────────────────────────────────────┘
```

## Design Principles

1. **Zero Look-Ahead Bias**: All technical indicators, rolling support/resistance levels, feature transforms, and probability calibrators strictly consume historical information at `<= t`.
2. **Honest Data Provenance**: Every snapshot, candle, prediction, and signal carries `data_freshness` (`LIVE`, `DELAYED`, `DEMO`, `STALE`) and `data_source`. Stale data automatically suppresses bullish/bearish execution signals.
3. **Independent Risk Veto**: The `RiskEngine` evaluates portfolio drawdown, daily loss, position limits, sector concentration, risk/reward ratio, and circuit breakers independently. ML confidence cannot bypass risk constraints.
4. **Extensible Multi-Market Calendar**: `EXCHANGE_SCHEDULES` in `app/market_data/calendar.py` isolates timezone, trading hours, and holiday calendars per exchange (`NSE`, `BSE`, `NASDAQ`, `CRYPTO`).
