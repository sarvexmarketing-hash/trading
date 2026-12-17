# AegisQuant AI — Institutional Stock Intelligence & Prediction Platform

AegisQuant AI is a full-stack quantitative stock market prediction, explainable trading signal, walk-forward backtesting, and simulated paper trading platform built initially for the Indian equity market (**NSE** & **BSE**, including NIFTY 50, NIFTY BANK, NIFTY NEXT 50, NIFTY MIDCAP 100, Sector Indices, and SENSEX), with extensible exchange/calendar adapters for US equities and crypto.

> **Statistical & Execution Integrity Notice**: All predictions are calibrated probabilistic estimates—never guaranteed outcomes. When live exchange feeds are not configured, data is explicitly labeled **DEMO** or **DELAYED**. Live real-money broker execution is disabled (`ALLOW_LIVE_EXECUTION=false`).

## Key Capabilities

- **Market Data Engine**: Vendor-agnostic `MarketDataProvider` interface (`DemoMarketDataProvider`, `YahooDelayedProvider`, `NseCsvProvider`), IST/UTC timezone normalization, NSE/BSE holiday & session awareness, OHLCV bounds validation, duplicate prevention, missing candle detection, corporate action split/bonus adjustment, and stale-data classification.
- **Causal Technical Analysis Engine**: Zero-look-ahead indicators (`SMA 20/50/100/200`, `EMA 9/20/50`, `RSI`, `MACD`, `Stochastic`, `ROC`, `Bollinger Bands`, `ATR`, `Historical Volatility`, `OBV`, `VWAP`, `Relative Volume`, support/resistance bounds, trend strength, breakouts, crossovers, and momentum divergence).
- **Multi-Model AI Prediction Engine**:
  - **Model A**: XGBoost + LightGBM tabular classifier & regressor
  - **Model B**: PyTorch 2-layer GRU/LSTM sequential forecaster
  - **Model C**: PyTorch Causal Temporal Transformer with market regime head
  - **Model D**: FinBERT financial sentiment & event impact scorer (with deterministic lexicon fallback)
  - **Model E**: Statistical baselines (Naive persistence, Historical return drift, ARIMA(1,0,1))
  - **Calibrated Ensemble**: Validation-weighted combination, Logistic/Platt probability calibration on the validation fold, model disagreement detection, and low-confidence flagging.
- **Independent Risk Management Engine**: Fixed-fractional volatility-scaled position sizing, ATR stop-loss calculation, max exposure, daily loss, drawdown, sector concentration, min Risk/Reward gate, and circuit breaker hard vetoes.
- **Walk-Forward Backtesting Engine**: Strict out-of-sample simulation with realistic NSE brokerage, STT, exchange fees, SEBI turnover fees, stamp duty, GST, and slippage.
- **Simulated Paper Trading**: Virtual INR portfolio, market/limit paper orders, risk-engine enforcement, realized/unrealized P&L, and immutable transaction/audit ledgers.
- **Institutional Dark Frontend**: Next.js 16 App Router, TypeScript, Tailwind CSS, TradingView Lightweight Charts, Recharts, Framer Motion, and 12 dedicated terminal views.

## Quick Start (Local Development)

### 1. Backend (Python 3.12 + FastAPI)
```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# Bootstrap instruments, historical demo candles, news, and trained models:
python -m app.bootstrap
# Start API server:
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### 2. Frontend (Next.js 16)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000`.

### 3. Docker Compose (PostgreSQL/TimescaleDB + Redis + Celery + FastAPI + Next.js)
```bash
cp .env.example .env
docker compose up --build
```

## Documentation Index

- [ARCHITECTURE.md](ARCHITECTURE.md)
- [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md)
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md)
- [MODEL_DOCUMENTATION.md](MODEL_DOCUMENTATION.md)
- [BACKTESTING_METHODOLOGY.md](BACKTESTING_METHODOLOGY.md)
- [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md)
- [SECURITY_AUDIT.md](SECURITY_AUDIT.md)
- [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md)
