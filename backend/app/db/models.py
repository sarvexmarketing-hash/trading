"""Normalized SQLAlchemy ORM models for the AegisQuant AI platform."""

from datetime import datetime, timezone
from decimal import Decimal
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="trader", nullable=False)  # admin | analyst | trader | viewer
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    portfolios: Mapped[list["Portfolio"]] = relationship(back_populates="user")
    risk_settings: Mapped[list["RiskSetting"]] = relationship(back_populates="user")


class Exchange(Base):
    __tablename__ = "exchanges"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False, index=True)  # NSE, BSE, NASDAQ, CRYPTO
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    country: Mapped[str] = mapped_column(String(64), default="IN", nullable=False)
    currency: Mapped[str] = mapped_column(String(16), default="INR", nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata", nullable=False)
    open_time: Mapped[str] = mapped_column(String(16), default="09:15", nullable=False)
    close_time: Mapped[str] = mapped_column(String(16), default="15:30", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    stocks: Mapped[list["Stock"]] = relationship(back_populates="exchange")


class Stock(Base):
    __tablename__ = "stocks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    exchange_id: Mapped[int] = mapped_column(ForeignKey("exchanges.id", ondelete="RESTRICT"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    isin: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    instrument_type: Mapped[str] = mapped_column(String(32), default="EQUITY", nullable=False)  # EQUITY | INDEX
    sector: Mapped[str] = mapped_column(String(80), default="General", nullable=False, index=True)
    industry: Mapped[str] = mapped_column(String(120), default="General", nullable=False)
    index_membership: Mapped[str | None] = mapped_column(String(120), nullable=True)  # e.g., NIFTY 50, NIFTY BANK
    market_cap_cr: Mapped[float | None] = mapped_column(Float, nullable=True)
    lot_size: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    tick_size: Mapped[float] = mapped_column(Float, default=0.05, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    exchange: Mapped["Exchange"] = relationship(back_populates="stocks")

    __table_args__ = (
        UniqueConstraint("symbol", "exchange_id", name="uq_stock_symbol_exchange"),
        Index("ix_stocks_sector_active", "sector", "is_active"),
    )


class HistoricalCandle(Base):
    __tablename__ = "historical_candles"

    stock_id: Mapped[int] = mapped_column(ForeignKey("stocks.id", ondelete="CASCADE"), primary_key=True)
    timeframe: Mapped[str] = mapped_column(String(16), primary_key=True)  # 1m, 5m, 15m, 30m, 1h, 1d, 1wk
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    open: Mapped[float] = mapped_column(Float, nullable=False)
    high: Mapped[float] = mapped_column(Float, nullable=False)
    low: Mapped[float] = mapped_column(Float, nullable=False)
    close: Mapped[float] = mapped_column(Float, nullable=False)
    adjusted_close: Mapped[float | None] = mapped_column(Float, nullable=True)
    volume: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    vwap: Mapped[float | None] = mapped_column(Float, nullable=True)
    data_source: Mapped[str] = mapped_column(String(64), default="demo", nullable=False)
    is_adjusted: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        CheckConstraint("high >= low", name="ck_candle_high_gte_low"),
        CheckConstraint("volume >= 0", name="ck_candle_volume_non_negative"),
        Index("ix_candles_stock_tf_ts_desc", "stock_id", "timeframe", "timestamp"),
    )


class MarketSnapshot(Base):
    __tablename__ = "market_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    stock_id: Mapped[int] = mapped_column(ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    last_price: Mapped[float] = mapped_column(Float, nullable=False)
    prev_close: Mapped[float] = mapped_column(Float, nullable=False)
    change: Mapped[float] = mapped_column(Float, nullable=False)
    change_pct: Mapped[float] = mapped_column(Float, nullable=False)
    volume: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    vwap: Mapped[float | None] = mapped_column(Float, nullable=True)
    market_status: Mapped[str] = mapped_column(String(32), nullable=False)  # OPEN | CLOSED | PRE_OPEN | HOLIDAY
    data_freshness: Mapped[str] = mapped_column(String(32), nullable=False)  # LIVE | DELAYED | DEMO | STALE
    data_source: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        Index("ix_snapshot_stock_ts", "stock_id", "timestamp"),
    )


class TechnicalIndicator(Base):
    __tablename__ = "technical_indicators"

    stock_id: Mapped[int] = mapped_column(ForeignKey("stocks.id", ondelete="CASCADE"), primary_key=True)
    timeframe: Mapped[str] = mapped_column(String(16), primary_key=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)

    sma_20: Mapped[float | None] = mapped_column(Float, nullable=True)
    sma_50: Mapped[float | None] = mapped_column(Float, nullable=True)
    sma_100: Mapped[float | None] = mapped_column(Float, nullable=True)
    sma_200: Mapped[float | None] = mapped_column(Float, nullable=True)
    ema_9: Mapped[float | None] = mapped_column(Float, nullable=True)
    ema_20: Mapped[float | None] = mapped_column(Float, nullable=True)
    ema_50: Mapped[float | None] = mapped_column(Float, nullable=True)

    rsi_14: Mapped[float | None] = mapped_column(Float, nullable=True)
    macd: Mapped[float | None] = mapped_column(Float, nullable=True)
    macd_signal: Mapped[float | None] = mapped_column(Float, nullable=True)
    macd_hist: Mapped[float | None] = mapped_column(Float, nullable=True)
    stoch_k: Mapped[float | None] = mapped_column(Float, nullable=True)
    stoch_d: Mapped[float | None] = mapped_column(Float, nullable=True)
    roc_10: Mapped[float | None] = mapped_column(Float, nullable=True)

    bb_upper: Mapped[float | None] = mapped_column(Float, nullable=True)
    bb_middle: Mapped[float | None] = mapped_column(Float, nullable=True)
    bb_lower: Mapped[float | None] = mapped_column(Float, nullable=True)
    atr_14: Mapped[float | None] = mapped_column(Float, nullable=True)
    hist_volatility_20: Mapped[float | None] = mapped_column(Float, nullable=True)

    obv: Mapped[float | None] = mapped_column(Float, nullable=True)
    vwap: Mapped[float | None] = mapped_column(Float, nullable=True)
    volume_ma_20: Mapped[float | None] = mapped_column(Float, nullable=True)
    relative_volume: Mapped[float | None] = mapped_column(Float, nullable=True)

    support_level: Mapped[float | None] = mapped_column(Float, nullable=True)
    resistance_level: Mapped[float | None] = mapped_column(Float, nullable=True)
    trend_strength: Mapped[float | None] = mapped_column(Float, nullable=True)
    extras: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class NewsArticle(Base):
    __tablename__ = "news_articles"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(120), nullable=False)
    url: Mapped[str] = mapped_column(String(1000), unique=True, nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), default="market", nullable=False)
    sector: Mapped[str | None] = mapped_column(String(80), nullable=True)
    primary_stock_id: Mapped[int | None] = mapped_column(ForeignKey("stocks.id", ondelete="SET NULL"), nullable=True, index=True)
    is_verified_source: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    data_label: Mapped[str] = mapped_column(String(32), default="DEMO", nullable=False)  # AUTHORIZED | RSS | DEMO
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    sentiments: Mapped[list["SentimentScore"]] = relationship(back_populates="article", cascade="all, delete-orphan")


class SentimentScore(Base):
    __tablename__ = "sentiment_scores"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    article_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("news_articles.id", ondelete="CASCADE"), nullable=False, index=True)
    stock_id: Mapped[int | None] = mapped_column(ForeignKey("stocks.id", ondelete="CASCADE"), nullable=True, index=True)
    model_name: Mapped[str] = mapped_column(String(64), default="finbert-lexicon", nullable=False)
    label: Mapped[str] = mapped_column(String(24), nullable=False)  # positive | negative | neutral
    positive_prob: Mapped[float] = mapped_column(Float, nullable=False)
    negative_prob: Mapped[float] = mapped_column(Float, nullable=False)
    neutral_prob: Mapped[float] = mapped_column(Float, nullable=False)
    net_score: Mapped[float] = mapped_column(Float, nullable=False)  # [-1.0, 1.0]
    impact_score: Mapped[float] = mapped_column(Float, nullable=False)  # [0.0, 1.0]
    scored_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    article: Mapped["NewsArticle"] = relationship(back_populates="sentiments")


class MLModel(Base):
    __tablename__ = "ml_models"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    family: Mapped[str] = mapped_column(String(64), nullable=False)  # xgboost | lstm | transformer | sentiment | baseline | ensemble
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    versions: Mapped[list["ModelVersion"]] = relationship(back_populates="model", cascade="all, delete-orphan")


class ModelVersion(Base):
    __tablename__ = "model_versions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    model_id: Mapped[int] = mapped_column(ForeignKey("ml_models.id", ondelete="CASCADE"), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    horizon: Mapped[str] = mapped_column(String(32), default="1d", nullable=False)
    artifact_path: Mapped[str] = mapped_column(String(500), nullable=False)
    mlflow_run_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    validation_metrics: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    oos_metrics: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    drift_metrics: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    beats_baseline: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="production", nullable=False)  # candidate | production | retired

    model: Mapped["MLModel"] = relationship(back_populates="versions")

    __table_args__ = (
        UniqueConstraint("model_id", "version", "horizon", name="uq_model_version_horizon"),
    )


class Prediction(Base):
    __tablename__ = "predictions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    stock_id: Mapped[int] = mapped_column(ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False, index=True)
    model_version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("model_versions.id", ondelete="SET NULL"), nullable=True)
    horizon: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # 15m | 1h | 1d | 5d | 10d
    prediction_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    target_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    reference_price: Mapped[float] = mapped_column(Float, nullable=False)
    predicted_direction: Mapped[str] = mapped_column(String(16), nullable=False)  # UP | DOWN | NEUTRAL
    prob_up: Mapped[float] = mapped_column(Float, nullable=False)
    expected_return_low: Mapped[float] = mapped_column(Float, nullable=False)
    expected_return_mid: Mapped[float] = mapped_column(Float, nullable=False)
    expected_return_high: Mapped[float] = mapped_column(Float, nullable=False)
    model_agreement: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_flag: Mapped[str] = mapped_column(String(32), nullable=False)  # HIGH | MODERATE | LOW_CONFIDENCE
    data_freshness: Mapped[str] = mapped_column(String(32), nullable=False)
    component_outputs: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)

    # Outcome tracking (only populated once target_timestamp has matured)
    is_matured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    actual_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_return: Mapped[float | None] = mapped_column(Float, nullable=True)
    was_direction_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_predictions_stock_horizon_ts", "stock_id", "horizon", "prediction_timestamp"),
    )


class TradingSignal(Base):
    __tablename__ = "trading_signals"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    stock_id: Mapped[int] = mapped_column(ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False, index=True)
    prediction_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("predictions.id", ondelete="SET NULL"), nullable=True)
    classification: Mapped[str] = mapped_column(String(24), nullable=False, index=True)  # STRONG BULLISH | BULLISH | NEUTRAL | BEARISH | STRONG BEARISH
    horizon: Mapped[str] = mapped_column(String(32), nullable=False)
    reference_price: Mapped[float] = mapped_column(Float, nullable=False)
    predicted_direction: Mapped[str] = mapped_column(String(16), nullable=False)
    expected_return_low: Mapped[float] = mapped_column(Float, nullable=False)
    expected_return_high: Mapped[float] = mapped_column(Float, nullable=False)
    prob_positive: Mapped[float] = mapped_column(Float, nullable=False)
    entry_zone_low: Mapped[float] = mapped_column(Float, nullable=False)
    entry_zone_high: Mapped[float] = mapped_column(Float, nullable=False)
    stop_loss: Mapped[float] = mapped_column(Float, nullable=False)
    target_1: Mapped[float] = mapped_column(Float, nullable=False)
    target_2: Mapped[float] = mapped_column(Float, nullable=False)
    risk_reward_ratio: Mapped[float] = mapped_column(Float, nullable=False)
    volatility_level: Mapped[str] = mapped_column(String(24), nullable=False)  # LOW | MODERATE | HIGH | EXTREME
    supporting_indicators: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    model_agreement: Mapped[float] = mapped_column(Float, nullable=False)
    prediction_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    data_freshness: Mapped[str] = mapped_column(String(32), nullable=False)
    risk_approved: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    risk_rejection_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class BacktestRun(Base):
    __tablename__ = "backtest_runs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    stock_id: Mapped[int] = mapped_column(ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False, index=True)
    strategy_name: Mapped[str] = mapped_column(String(64), nullable=False)  # xgboost | lstm | technical | ensemble
    timeframe: Mapped[str] = mapped_column(String(16), default="1d", nullable=False)
    start_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    initial_capital: Mapped[float] = mapped_column(Float, nullable=False)
    final_capital: Mapped[float] = mapped_column(Float, nullable=False)
    total_return_pct: Mapped[float] = mapped_column(Float, nullable=False)
    cagr_pct: Mapped[float] = mapped_column(Float, nullable=False)
    win_rate_pct: Mapped[float] = mapped_column(Float, nullable=False)
    profit_factor: Mapped[float] = mapped_column(Float, nullable=False)
    max_drawdown_pct: Mapped[float] = mapped_column(Float, nullable=False)
    sharpe_ratio: Mapped[float] = mapped_column(Float, nullable=False)
    sortino_ratio: Mapped[float] = mapped_column(Float, nullable=False)
    avg_win_pct: Mapped[float] = mapped_column(Float, nullable=False)
    avg_loss_pct: Mapped[float] = mapped_column(Float, nullable=False)
    num_trades: Mapped[int] = mapped_column(Integer, nullable=False)
    avg_holding_bars: Mapped[float] = mapped_column(Float, nullable=False)
    total_costs_inr: Mapped[float] = mapped_column(Float, nullable=False)
    config: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    equity_curve: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    trades: Mapped[list["BacktestTrade"]] = relationship(back_populates="backtest_run", cascade="all, delete-orphan")


class BacktestTrade(Base):
    __tablename__ = "backtest_trades"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    backtest_run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("backtest_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    side: Mapped[str] = mapped_column(String(16), nullable=False)  # LONG | SHORT
    entry_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    exit_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    entry_price: Mapped[float] = mapped_column(Float, nullable=False)
    exit_price: Mapped[float] = mapped_column(Float, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    gross_pnl: Mapped[float] = mapped_column(Float, nullable=False)
    transaction_cost: Mapped[float] = mapped_column(Float, nullable=False)
    slippage_cost: Mapped[float] = mapped_column(Float, nullable=False)
    net_pnl: Mapped[float] = mapped_column(Float, nullable=False)
    return_pct: Mapped[float] = mapped_column(Float, nullable=False)
    exit_reason: Mapped[str] = mapped_column(String(64), nullable=False)  # TARGET | STOP_LOSS | SIGNAL_EXIT | END_OF_TEST
    holding_bars: Mapped[int] = mapped_column(Integer, nullable=False)

    backtest_run: Mapped["BacktestRun"] = relationship(back_populates="trades")


class Portfolio(Base):
    __tablename__ = "portfolios"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), default="Primary Paper Portfolio", nullable=False)
    currency: Mapped[str] = mapped_column(String(16), default="INR", nullable=False)
    initial_cash: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("1000000.00"), nullable=False)
    cash_balance: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("1000000.00"), nullable=False)
    available_margin: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("1000000.00"), nullable=False)
    realized_pnl: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)
    daily_realized_pnl: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)
    peak_equity: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("1000000.00"), nullable=False)
    consecutive_losses: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_paper: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="portfolios")
    orders: Mapped[list["PaperOrder"]] = relationship(back_populates="portfolio", cascade="all, delete-orphan")
    executions: Mapped[list["PaperExecution"]] = relationship(back_populates="portfolio", cascade="all, delete-orphan")
    positions: Mapped[list["PaperPosition"]] = relationship(back_populates="portfolio", cascade="all, delete-orphan")
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="portfolio", cascade="all, delete-orphan")
    snapshots: Mapped[list["PortfolioSnapshot"]] = relationship(back_populates="portfolio", cascade="all, delete-orphan")


class PaperOrder(Base):
    __tablename__ = "paper_orders"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    portfolio_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False, index=True)
    stock_id: Mapped[int] = mapped_column(ForeignKey("stocks.id", ondelete="RESTRICT"), nullable=False, index=True)
    side: Mapped[str] = mapped_column(String(8), nullable=False)  # BUY | SELL
    order_type: Mapped[str] = mapped_column(String(16), default="MARKET", nullable=False)  # MARKET | LIMIT | STOP_LOSS | TARGET
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    filled_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    remaining_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    limit_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    stop_loss: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    filled_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    slippage_bps: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    charges: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="OPEN", nullable=False, index=True)  # OPEN | PARTIAL | FILLED | REJECTED | CANCELLED | FAILED
    rejection_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    strategy_tag: Mapped[str | None] = mapped_column(String(64), nullable=True)
    session_checked: Mapped[str | None] = mapped_column(String(32), nullable=True)
    data_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    data_freshness: Mapped[str] = mapped_column(String(32), default="DEMO", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    filled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    portfolio: Mapped["Portfolio"] = relationship(back_populates="orders")
    executions: Mapped[list["PaperExecution"]] = relationship(back_populates="order", cascade="all, delete-orphan")


class PaperPosition(Base):
    __tablename__ = "paper_positions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    portfolio_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False, index=True)
    stock_id: Mapped[int] = mapped_column(ForeignKey("stocks.id", ondelete="RESTRICT"), nullable=False, index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    avg_entry_price: Mapped[float] = mapped_column(Float, nullable=False)
    stop_loss: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    portfolio: Mapped["Portfolio"] = relationship(back_populates="positions")

    __table_args__ = (
        UniqueConstraint("portfolio_id", "stock_id", name="uq_position_portfolio_stock"),
    )


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    portfolio_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False, index=True)
    order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("paper_orders.id", ondelete="SET NULL"), nullable=True)
    stock_id: Mapped[int | None] = mapped_column(ForeignKey("stocks.id", ondelete="SET NULL"), nullable=True)
    txn_type: Mapped[str] = mapped_column(String(24), nullable=False)  # BUY | SELL | DEPOSIT | FEE
    quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    price: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    gross_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    charges: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)
    net_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    realized_pnl: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    portfolio: Mapped["Portfolio"] = relationship(back_populates="transactions")


class RiskSetting(Base):
    __tablename__ = "risk_settings"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    max_risk_per_trade_pct: Mapped[float] = mapped_column(Float, default=1.5, nullable=False)
    max_position_pct: Mapped[float] = mapped_column(Float, default=15.0, nullable=False)
    max_total_exposure_pct: Mapped[float] = mapped_column(Float, default=80.0, nullable=False)
    max_daily_loss_pct: Mapped[float] = mapped_column(Float, default=3.0, nullable=False)
    max_drawdown_pct: Mapped[float] = mapped_column(Float, default=12.0, nullable=False)
    min_risk_reward: Mapped[float] = mapped_column(Float, default=1.5, nullable=False)
    max_sector_concentration_pct: Mapped[float] = mapped_column(Float, default=35.0, nullable=False)
    atr_stop_multiplier: Mapped[float] = mapped_column(Float, default=2.0, nullable=False)
    max_consecutive_losses: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    max_correlated_positions: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    disable_low_vol_signals: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    disable_midcap_signals: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    circuit_breaker_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    allow_stale_data_signals: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="risk_settings")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class ExperimentRun(Base):
    __tablename__ = "experiment_runs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    experiment_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    dataset_version: Mapped[str] = mapped_column(String(64), nullable=False)
    feature_version: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    horizon: Mapped[str] = mapped_column(String(16), nullable=False)
    train_period: Mapped[str] = mapped_column(String(80), nullable=False)
    val_period: Mapped[str] = mapped_column(String(80), nullable=False)
    test_period: Mapped[str] = mapped_column(String(80), nullable=False)
    market_regime: Mapped[str] = mapped_column(String(64), default="ALL", nullable=False)
    cost_assumptions: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    phase8_baseline_metrics: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    delta_vs_phase8: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    accepted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rejection_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class PaperExecution(Base):
    __tablename__ = "paper_executions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("paper_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    portfolio_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False, index=True)
    stock_id: Mapped[int] = mapped_column(ForeignKey("stocks.id", ondelete="RESTRICT"), nullable=False, index=True)
    side: Mapped[str] = mapped_column(String(8), nullable=False)
    fill_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    reference_price: Mapped[float] = mapped_column(Float, nullable=False)
    fill_price: Mapped[float] = mapped_column(Float, nullable=False)
    spread_bps: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    impact_bps: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    slippage_bps: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    brokerage_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    statutory_charges_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total_charges_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    realized_pnl_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_partial: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    order: Mapped["PaperOrder"] = relationship(back_populates="executions")
    portfolio: Mapped["Portfolio"] = relationship(back_populates="executions")


class PortfolioSnapshot(Base):
    __tablename__ = "portfolio_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    portfolio_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    total_equity: Mapped[float] = mapped_column(Float, nullable=False)
    cash_balance: Mapped[float] = mapped_column(Float, nullable=False)
    invested_value: Mapped[float] = mapped_column(Float, nullable=False)
    realized_pnl: Mapped[float] = mapped_column(Float, nullable=False)
    unrealized_pnl: Mapped[float] = mapped_column(Float, nullable=False)
    daily_pnl: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    drawdown_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    exposure_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    portfolio: Mapped["Portfolio"] = relationship(back_populates="snapshots")


class PredictionLedger(Base):
    """Immutable append-only ledger of all issued predictions. Never overwritten."""
    __tablename__ = "prediction_ledger"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    stock_id: Mapped[int] = mapped_column(ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    sector: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    prediction_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    target_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    horizon: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    data_source: Mapped[str] = mapped_column(String(64), nullable=False)
    data_freshness: Mapped[str] = mapped_column(String(32), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    feature_version: Mapped[str] = mapped_column(String(64), default="phase9_51f", nullable=False)
    predicted_direction: Mapped[str] = mapped_column(String(16), nullable=False)
    predicted_return_mid: Mapped[float] = mapped_column(Float, nullable=False)
    prob_up: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_flag: Mapped[str] = mapped_column(String(32), nullable=False)
    regime: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    no_trade_status: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    no_trade_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    entry_reference_price: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    outcome: Mapped["PredictionOutcome | None"] = relationship(back_populates="ledger_entry", uselist=False)


class PredictionOutcome(Base):
    """Separate outcome record created once PredictionLedger horizon expires."""
    __tablename__ = "prediction_outcomes"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    ledger_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("prediction_ledger.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    actual_price: Mapped[float] = mapped_column(Float, nullable=False)
    actual_return: Mapped[float] = mapped_column(Float, nullable=False)
    was_direction_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    abs_error: Mapped[float] = mapped_column(Float, nullable=False)
    sq_error: Mapped[float] = mapped_column(Float, nullable=False)
    brier_term: Mapped[float] = mapped_column(Float, nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    ledger_entry: Mapped["PredictionLedger"] = relationship(back_populates="outcome")


class RiskEvent(Base):
    __tablename__ = "risk_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    portfolio_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("portfolios.id", ondelete="SET NULL"), nullable=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)  # VETO | REGIME_SAFETY | DRAWDOWN | DAILY_LOSS | CONSECUTIVE_LOSS | CIRCUIT_BREAKER
    severity: Mapped[str] = mapped_column(String(16), default="WARNING", nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class StrategyPerformance(Base):
    __tablename__ = "strategy_performance"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    strategy_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    benchmark_name: Mapped[str] = mapped_column(String(64), default="NIFTY50_PASSIVE", nullable=False)
    period_label: Mapped[str] = mapped_column(String(64), nullable=False)
    total_signals: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    accepted_signals: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rejected_signals: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    executed_trades: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    win_rate_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    avg_pnl_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    profit_factor: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    max_drawdown_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    sharpe_ratio: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    sortino_ratio: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    gross_return_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    net_return_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    benchmark_return_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class MarketDataHealthLog(Base):
    __tablename__ = "market_data_health_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    provider_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False)  # HEALTHY | DEGRADED | UNAVAILABLE
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class NotificationPreference(Base):
    __tablename__ = "notification_preferences"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    on_paper_trade: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    on_order_rejection: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    on_stop_loss_target: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    on_risk_breach: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    on_stale_data: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    on_provider_outage: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    on_model_degradation: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AlertNotification(Base):
    __tablename__ = "alert_notifications"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    alert_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(16), default="INFO", nullable=False)  # INFO | WARNING | CRITICAL
    symbol: Mapped[str | None] = mapped_column(String(32), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(String(600), nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class StrategyResearchRun(Base):
    """Persisted Phase 11 Quantitative Strategy Research, Cost Attribution & Validation Result."""
    __tablename__ = "strategy_research_runs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    experiment_group: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    strategy_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    universe_tier: Mapped[str] = mapped_column(String(48), default="ALL_NSE", nullable=False)
    segment: Mapped[str] = mapped_column(String(24), default="DELIVERY", nullable=False)
    horizon_days: Mapped[int] = mapped_column(Integer, default=10, nullable=False, index=True)
    exit_mode: Mapped[str] = mapped_column(String(48), default="ATR_TRAILING", nullable=False)
    period_start: Mapped[str] = mapped_column(String(32), nullable=False)
    period_end: Mapped[str] = mapped_column(String(32), nullable=False)
    selection_status: Mapped[str] = mapped_column(String(64), nullable=False, index=True)  # Invalidated | Research only | Candidate for controlled paper trading | Robust paper-trading candidate
    sample_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_signals: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    directional_accuracy_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    precision_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    recall_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    gross_return_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    net_return_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    cagr_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    max_drawdown_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    sharpe_ratio: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    sortino_ratio: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    profit_factor: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    win_rate_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    avg_win_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    avg_loss_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    expectancy_per_trade_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    turnover_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total_costs_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total_slippage_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    exposure_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    bootstrap_ci_low_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    bootstrap_ci_high_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    bootstrap_p_value: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    benchmark_name: Mapped[str] = mapped_column(String(48), default="NIFTY50_PASSIVE", nullable=False)
    benchmark_return_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    excess_return_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    frozen_params: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    regime_breakdown: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    sector_breakdown: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    fold_stability: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    sensitivity_grid: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    equity_curve: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    execution_engine_version: Mapped[str] = mapped_column(String(48), default="phase11_legacy", nullable=False)
    survivorship_status: Mapped[str] = mapped_column(String(64), default="SURVIVORSHIP_BIASED_2026_CONSTITUENTS", nullable=False)
    purge_embargo_bars: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    integrity_flags: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(600), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    trades: Mapped[list["ResearchTradeAttribution"]] = relationship(back_populates="run", cascade="all, delete-orphan")


class ResearchTradeAttribution(Base):
    """Per-trade execution & cost attribution row for Phase 10 Audit and Phase 11 Strategy Runs."""
    __tablename__ = "research_trade_attributions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("strategy_research_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    sector: Mapped[str] = mapped_column(String(80), nullable=False)
    cap_tier: Mapped[str] = mapped_column(String(32), nullable=False)
    regime: Mapped[str] = mapped_column(String(64), nullable=False)
    side: Mapped[str] = mapped_column(String(8), default="BUY", nullable=False)
    entry_date: Mapped[str] = mapped_column(String(32), nullable=False)
    exit_date: Mapped[str] = mapped_column(String(32), nullable=False)
    holding_days: Mapped[int] = mapped_column(Integer, nullable=False)
    entry_price: Mapped[float] = mapped_column(Float, nullable=False)
    exit_price: Mapped[float] = mapped_column(Float, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    exit_reason: Mapped[str] = mapped_column(String(32), nullable=False)
    gross_pnl_inr: Mapped[float] = mapped_column(Float, nullable=False)
    brokerage_inr: Mapped[float] = mapped_column(Float, nullable=False)
    statutory_charges_inr: Mapped[float] = mapped_column(Float, nullable=False)
    slippage_inr: Mapped[float] = mapped_column(Float, nullable=False)
    net_pnl_inr: Mapped[float] = mapped_column(Float, nullable=False)
    net_return_pct: Mapped[float] = mapped_column(Float, nullable=False)
    mfe_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    mae_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    run: Mapped["StrategyResearchRun"] = relationship(back_populates="trades")


class HistoricalConstituent(Base):
    """Point-in-time historical NSE constituent, corporate-action, delisting & survivorship audit ledger."""
    __tablename__ = "historical_constituents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    company_name: Mapped[str] = mapped_column(String(160), nullable=False)
    index_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    sector: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # ACTIVE | DELISTED | MERGED | DEMERGED | RENAMED
    effective_from: Mapped[str | None] = mapped_column(String(32), nullable=True)
    effective_to: Mapped[str | None] = mapped_column(String(32), nullable=True)
    alias_or_successor: Mapped[str | None] = mapped_column(String(64), nullable=True)
    vendor_data_available: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    bars_available: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(400), nullable=True)
    audited_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ResearchExperimentManifest(Base):
    """Phase 13 immutable experiment manifest guaranteeing full config, seed, environment & data lineage."""
    __tablename__ = "research_experiment_manifests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    experiment_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("strategy_research_runs.id", ondelete="SET NULL"), nullable=True, index=True)
    strategy_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    strategy_version: Mapped[str] = mapped_column(String(32), default="phase13_v1", nullable=False)
    execution_engine_version: Mapped[str] = mapped_column(String(48), nullable=False)
    feature_engine_version: Mapped[str] = mapped_column(String(48), default="phase9_51f_causal_v1", nullable=False)
    dataset_identifier: Mapped[str] = mapped_column(String(80), nullable=False)
    dataset_snapshot_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    security_universe_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    corporate_action_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    data_provenance: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    data_source: Mapped[str] = mapped_column(String(64), nullable=False)
    dataset_start_date: Mapped[str] = mapped_column(String(32), nullable=False)
    dataset_end_date: Mapped[str] = mapped_column(String(32), nullable=False)
    universe_definition: Mapped[str] = mapped_column(String(120), nullable=False)
    constituent_version: Mapped[str] = mapped_column(String(64), nullable=False)
    corporate_action_policy: Mapped[str] = mapped_column(String(80), nullable=False)
    cost_model_version: Mapped[str] = mapped_column(String(48), default="indian_segment_v2", nullable=False)
    slippage_assumptions: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    entry_exit_rules: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    optimization_params: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    train_period: Mapped[str] = mapped_column(String(64), nullable=False)
    val_period: Mapped[str] = mapped_column(String(64), nullable=False)
    test_period: Mapped[str] = mapped_column(String(64), nullable=False)
    purge_embargo_config: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    random_seed: Mapped[int] = mapped_column(Integer, default=42, nullable=False)
    git_commit_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    runtime_versions: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    integrity_classification: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    universe_completeness_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    config_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    replay_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)  # PENDING | EXACT_MATCH | MISMATCH | NON_REPLAYABLE_LEGACY
    replay_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    independent_validation: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    robustness_summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class PointInTimeUniverseRecord(Base):
    """Phase 13 expanded NSE/BSE point-in-time listing, corporate-action, suspension & completeness ledger."""
    __tablename__ = "pit_universe_registry"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    exchange: Mapped[str] = mapped_column(String(16), nullable=False, index=True)  # NSE | BSE
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    isin: Mapped[str | None] = mapped_column(String(32), nullable=True)
    company_name: Mapped[str] = mapped_column(String(160), nullable=False)
    former_names: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    former_symbols: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    corporate_events: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    historical_index_membership: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    historical_sector: Mapped[str] = mapped_column(String(80), nullable=False)
    valid_from: Mapped[str | None] = mapped_column(String(32), nullable=True)
    valid_to: Mapped[str | None] = mapped_column(String(32), nullable=True)
    listing_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # ACTIVE | DELISTED | MERGED | DEMERGED | RENAMED | SUSPENDED
    data_status: Mapped[str] = mapped_column(String(48), nullable=False, index=True)  # POINT_IN_TIME_VERIFIED | PARTIALLY_VERIFIED | SURVIVORSHIP_BIASED | INCOMPLETE_HISTORY | UNVERIFIED
    bars_present: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    expected_bars: Mapped[int] = mapped_column(Integer, default=2467, nullable=False)
    completeness_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    corporate_action_adjusted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("exchange", "symbol", name="uq_pit_exchange_symbol"),
    )


class StrategyGovernanceRecord(Base):
    """Phase 13 formal strategy lifecycle & 13-gate promotion state."""
    __tablename__ = "strategy_governance_records"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    strategy_name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    lifecycle_stage: Mapped[str] = mapped_column(String(32), default="RESEARCH", nullable=False, index=True)  # RESEARCH | VALIDATION_PENDING | RESEARCH_CANDIDATE | PAPER_TRIAL | PAPER_VALIDATED | REJECTED | RETIRED
    current_manifest_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    latest_validation_summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    promotion_gates_result: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    blocking_findings_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    approved_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    approval_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class StrategyLifecycleTransition(Base):
    """Immutable audit log of every strategy lifecycle promotion attempt or rejection."""
    __tablename__ = "strategy_lifecycle_transitions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    strategy_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    from_stage: Mapped[str] = mapped_column(String(32), nullable=False)
    to_stage: Mapped[str] = mapped_column(String(32), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # INITIALIZED | APPROVED | BLOCKED
    actor_email: Mapped[str] = mapped_column(String(255), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    manifest_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    evidence_summary: Mapped[str] = mapped_column(Text, nullable=False)
    gate_failures: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class ResearchAuditFinding(Base):
    """Automated read-only research integrity & anti-leakage audit finding."""
    __tablename__ = "research_audit_findings"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    audit_run_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, index=True)  # CRITICAL | HIGH | MEDIUM | LOW | INFO
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    affected_experiment_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    strategy_name: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    evidence: Mapped[str] = mapped_column(Text, nullable=False)
    code_or_data_ref: Mapped[str] = mapped_column(String(200), nullable=False)
    recommended_remediation: Mapped[str] = mapped_column(Text, nullable=False)
    blocks_promotion: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


# =====================================================================
# PHASE 14: INSTITUTIONAL INDIAN MARKET DATA INFRASTRUCTURE
# =====================================================================

class MarketDataSourceRegistry(Base):
    """Registered market data source provenance, licensing & coverage metadata."""
    __tablename__ = "market_data_sources"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    source_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    source_name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)  # NSE_BHAVCOPY | BSE_BHAVCOPY | INDEX_CONSTITUENTS | CORPORATE_ACTIONS | SECURITY_MASTER | DELISTED_REGISTRY | PUBLIC_DELAYED_FEED
    licensing_status: Mapped[str] = mapped_column(String(48), nullable=False)  # AUTHORIZED_LICENSED | PUBLIC_DELAYED_NON_COMMERCIAL | UNCONFIGURED_REQUIRES_LICENSE | LOCAL_ARCHIVE_UNVERIFIED
    redistribution_allowed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_official_exchange: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    schema_version: Mapped[str] = mapped_column(String(32), default="v1.0", nullable=False)
    coverage_start: Mapped[str | None] = mapped_column(String(32), nullable=True)
    coverage_end: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ingestion_status: Mapped[str] = mapped_column(String(32), default="UNCONFIGURED", nullable=False)  # ACTIVE | DELAYED_ONLY | UNAVAILABLE | UNCONFIGURED
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class RawDataArchiveRecord(Base):
    """Immutable raw source artifact ledger with SHA-256 checksum & duplicate/corruption tracking."""
    __tablename__ = "raw_data_archives"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    archive_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    source_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    original_filename: Mapped[str] = mapped_column(String(200), nullable=False)
    storage_uri: Mapped[str] = mapped_column(String(400), nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    byte_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    download_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    publication_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    schema_version: Mapped[str] = mapped_column(String(32), default="v1.0", nullable=False)
    ingestion_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # VERIFIED | DUPLICATE_REJECTED | CORRUPTED | SCHEMA_MISMATCH | REPROCESSED
    reprocessed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    validation_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SecurityMaster(Base):
    """Permanent ISIN + Exchange security identity independent of mutable ticker symbols."""
    __tablename__ = "security_master"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    isin: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    exchange: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    primary_symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    company_name: Mapped[str] = mapped_column(String(200), nullable=False)
    sector: Mapped[str] = mapped_column(String(80), default="General", nullable=False)
    historical_symbols: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    listing_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    delisting_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False, index=True)  # ACTIVE | DELISTED | MERGED | DEMERGED | SUSPENDED | RENAMED
    corporate_action_refs: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    validity_start: Mapped[str | None] = mapped_column(String(32), nullable=True)
    validity_end: Mapped[str | None] = mapped_column(String(32), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(48), default="PARTIALLY_VERIFIED", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    symbol_histories: Mapped[list["SecuritySymbolHistory"]] = relationship(back_populates="security", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("exchange", "primary_symbol", name="uq_secmaster_exch_sym"),
    )


class SecuritySymbolHistory(Base):
    """Point-in-time symbol-to-ISIN mapping intervals for renamed/merged/demerged entities."""
    __tablename__ = "security_symbol_history"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    security_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("security_master.id", ondelete="CASCADE"), nullable=False, index=True)
    exchange: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    valid_from: Mapped[str] = mapped_column(String(32), nullable=False)
    valid_to: Mapped[str | None] = mapped_column(String(32), nullable=True)
    change_reason: Mapped[str] = mapped_column(String(64), nullable=False)  # IPO | RENAME | MERGER | DEMERGER | DELISTING
    source_ref: Mapped[str] = mapped_column(String(120), nullable=False)

    security: Mapped["SecurityMaster"] = relationship(back_populates="symbol_histories")


class HistoricalIndexMembership(Base):
    """Point-in-time index constituent membership intervals across NIFTY & BSE indices."""
    __tablename__ = "historical_index_memberships"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    index_code: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    security_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("security_master.id", ondelete="SET NULL"), nullable=True, index=True)
    isin: Mapped[str | None] = mapped_column(String(32), nullable=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    effective_from: Mapped[str | None] = mapped_column(String(32), nullable=True)
    effective_to: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source_ref: Mapped[str] = mapped_column(String(160), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(48), nullable=False, index=True)  # POINT_IN_TIME_VERIFIED | PARTIALLY_VERIFIED | UNAVAILABLE | SURVIVORSHIP_BIASED
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class CorporateActionLedger(Base):
    """Point-in-time corporate action registry across splits, bonuses, dividends, rights, mergers & ISIN changes."""
    __tablename__ = "corporate_actions_ledger"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    security_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("security_master.id", ondelete="SET NULL"), nullable=True, index=True)
    exchange: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    isin: Mapped[str | None] = mapped_column(String(32), nullable=True)
    action_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # SPLIT | BONUS | DIVIDEND | RIGHTS | MERGER | DEMERGER | SYMBOL_CHANGE | ISIN_CHANGE
    ex_date: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    ratio_or_amount: Mapped[str] = mapped_column(String(64), nullable=False)
    price_adjustment_factor: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    volume_adjustment_factor: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    source_already_adjusted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(48), default="PARTIALLY_VERIFIED", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class RawAdjustedBarStore(Base):
    """Separate storage of unadjusted raw exchange OHLCV and corporate-action adjusted OHLCV."""
    __tablename__ = "raw_adjusted_ohlcv_bars"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    security_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("security_master.id", ondelete="SET NULL"), nullable=True, index=True)
    exchange: Mapped[str] = mapped_column(String(16), nullable=False)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    bar_date: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    raw_open: Mapped[float] = mapped_column(Float, nullable=False)
    raw_high: Mapped[float] = mapped_column(Float, nullable=False)
    raw_low: Mapped[float] = mapped_column(Float, nullable=False)
    raw_close: Mapped[float] = mapped_column(Float, nullable=False)
    raw_volume: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    adj_open: Mapped[float] = mapped_column(Float, nullable=False)
    adj_high: Mapped[float] = mapped_column(Float, nullable=False)
    adj_low: Mapped[float] = mapped_column(Float, nullable=False)
    adj_close: Mapped[float] = mapped_column(Float, nullable=False)
    adj_volume: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cumulative_factor: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    adjustment_version: Mapped[str] = mapped_column(String(48), default="ca_v1", nullable=False)
    source_id: Mapped[str] = mapped_column(String(64), nullable=False)

    __table_args__ = (
        UniqueConstraint("exchange", "symbol", "bar_date", "source_id", name="uq_raw_adj_bar"),
    )


class DatasetSnapshot(Base):
    """Immutable versioned dataset snapshot bound to Phase 13/14 experiment manifests."""
    __tablename__ = "dataset_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    snapshot_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    security_universe_version: Mapped[str] = mapped_column(String(64), nullable=False)
    corporate_action_version: Mapped[str] = mapped_column(String(64), nullable=False)
    constituent_version: Mapped[str] = mapped_column(String(64), nullable=False)
    included_security_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    date_start: Mapped[str] = mapped_column(String(32), nullable=False)
    date_end: Mapped[str] = mapped_column(String(32), nullable=False)
    source_checksums: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    missing_data_report: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    completeness_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    pit_classification: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    frozen_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class DataReconciliationIssue(Base):
    """Data reconciliation & quality issue ledger (never silently auto-overwriting raw prices)."""
    __tablename__ = "data_reconciliation_issues"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    reconciliation_run_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, index=True)  # CRITICAL | HIGH | MEDIUM | LOW | INFO
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    exchange: Mapped[str] = mapped_column(String(16), nullable=False)
    symbol: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    bar_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    original_values: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    proposed_action: Mapped[str] = mapped_column(Text, nullable=False)
    auto_corrected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    details: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# =====================================================================
# PHASE 15: LICENSED MARKET DATA ACQUISITION & MULTI-SOURCE RECONCILIATION
# =====================================================================

class ProviderOnboardingRecord(Base):
    """Tracks licensed market-data vendor credential configuration, license status & ingestion readiness."""
    __tablename__ = "provider_onboarding_records"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    provider_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    provider_name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False)  # EXCHANGE_ARCHIVE | BROKER_API | INSTITUTIONAL_VENDOR | GLOBAL_VENDOR
    licensing_status: Mapped[str] = mapped_column(String(48), nullable=False)  # LICENSE_VERIFIED | PUBLIC_NON_COMMERCIAL | UNLICENSED_REQUIRES_SUBSCRIPTION
    credentials_configured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    license_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    connection_status: Mapped[str] = mapped_column(String(48), default="UNCONFIGURED", nullable=False, index=True)  # CONNECTED | MISSING_CREDENTIALS | AUTH_FAILED | LICENSE_UNVERIFIED | UNCONFIGURED
    supported_granularity: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    delisted_supported: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rate_limit_rpm: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class ProviderRequestLog(Base):
    """Immutable audit trail of licensed provider requests, auth failures, retries & checksums."""
    __tablename__ = "provider_request_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    request_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    endpoint_or_interface: Mapped[str] = mapped_column(String(120), nullable=False)
    symbol: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    status_code: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    outcome: Mapped[str] = mapped_column(String(48), nullable=False, index=True)  # SUCCESS | AUTH_ERROR | LICENSE_ERROR | RATE_LIMITED | SCHEMA_ERROR | BLOCKED_MISSING_CREDS
    records_returned: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class MultiSourceReconciliationRecord(Base):
    """Cross-provider bar comparison & discrepancy ledger (never auto-selects winner silently)."""
    __tablename__ = "multi_source_reconciliation_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    recon_run_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    exchange: Mapped[str] = mapped_column(String(16), nullable=False)
    bar_date: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    provider_a: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_b: Mapped[str] = mapped_column(String(64), nullable=False)
    discrepancy_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)  # OHLC_DIFF | VOLUME_DIFF | MISSING_SESSION | CA_DISCONTINUITY | SYMBOL_MAPPING_MISMATCH | CALENDAR_MISMATCH | DUPLICATE_RECORD | SUSPICIOUS_ADJUSTMENT
    severity: Mapped[str] = mapped_column(String(16), nullable=False, index=True)  # CRITICAL | HIGH | MEDIUM | LOW | INFO
    provider_a_values: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    provider_b_values: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    tolerance_breached: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    reconciliation_decision: Mapped[str] = mapped_column(String(48), default="MANUAL_REVIEW_REQUIRED", nullable=False)  # MANUAL_REVIEW_REQUIRED | MATCHED_WITHIN_TOLERANCE | SOURCE_UNAVAILABLE
    notes: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SnapshotAcquisitionBlocker(Base):
    """Explicit prerequisite & licensing blockers preventing SNAP-NSE-BSE-LICENSED-V2 minting."""
    __tablename__ = "snapshot_acquisition_blockers"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    target_snapshot_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    blocker_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)  # CRITICAL | HIGH | MEDIUM
    affected_scope: Mapped[str] = mapped_column(String(160), nullable=False)
    details: Mapped[str] = mapped_column(Text, nullable=False)
    remediation: Mapped[str] = mapped_column(Text, nullable=False)
    is_resolved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


# =====================================================================
# PHASE 16A: INSTITUTIONAL PROVIDER EVALUATION, PROCUREMENT, BENCHMARK & SAMPLE VALIDATION
# =====================================================================

class ProviderEvaluationRecord(Base):
    """Structured commercial, technical, licensing & evidence evaluation matrix across candidate vendors."""
    __tablename__ = "provider_evaluation_records"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    provider_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    provider_name: Mapped[str] = mapped_column(String(160), nullable=False)
    product_name: Mapped[str] = mapped_column(String(160), nullable=False)
    official_website: Mapped[str] = mapped_column(String(256), nullable=False)
    documentation_url: Mapped[str] = mapped_column(String(256), nullable=False)
    exchange_coverage: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    data_types: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    historical_coverage: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    delisted_coverage: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    index_constituent_coverage: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    corporate_action_coverage: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    api_availability: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    bulk_archive_availability: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    authentication_method: Mapped[str] = mapped_column(String(200), nullable=False)
    published_pricing: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    quotation_status: Mapped[str] = mapped_column(String(64), nullable=False)
    license_status: Mapped[str] = mapped_column(String(64), nullable=False)
    research_use_permission: Mapped[str] = mapped_column(Text, nullable=False)
    retention_permission: Mapped[str] = mapped_column(Text, nullable=False)
    redistribution_permission: Mapped[str] = mapped_column(Text, nullable=False)
    technical_readiness: Mapped[str] = mapped_column(String(48), nullable=False)
    evaluation_notes: Mapped[str] = mapped_column(Text, nullable=False)
    verification_date: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence_references: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class VendorProcurementRecord(Base):
    """Institutional vendor procurement, inquiry, quotation & legal review ledger (never stores API secrets)."""
    __tablename__ = "vendor_procurement_records"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    procurement_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    provider_name: Mapped[str] = mapped_column(String(160), nullable=False)
    contact_status: Mapped[str] = mapped_column(String(48), default="NOT_CONTACTED", nullable=False, index=True)
    inquiry_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    requested_products: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    requested_historical_period: Mapped[str] = mapped_column(String(80), nullable=False)
    requested_exchanges: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    requested_sample: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    quotation_received: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    cost_currency: Mapped[str] = mapped_column(String(16), default="INR", nullable=False)
    one_time_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    monthly_recurring_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    annual_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    taxes: Mapped[str | None] = mapped_column(String(120), nullable=True)
    additional_charges: Mapped[str | None] = mapped_column(Text, nullable=True)
    contract_duration: Mapped[str | None] = mapped_column(String(80), nullable=True)
    usage_rights: Mapped[str | None] = mapped_column(Text, nullable=True)
    retention_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    renewal_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    approval_status: Mapped[str] = mapped_column(String(48), default="AWAITING_OWNER_DECISION", nullable=False, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class ProviderCoverageBenchmarkRun(Base):
    """Deterministic multi-category security & PIT coverage benchmark (never collapses gaps into 1 headline number)."""
    __tablename__ = "provider_coverage_benchmark_runs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    benchmark_run_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    securities_evaluated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    category_scores: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    per_security_results: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    provenance_summary: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class SampleDataValidationRun(Base):
    """Immutable SHA-256 audit log of authorized vendor sample file schema & integrity validation (distinct from full archive)."""
    __tablename__ = "sample_data_validation_runs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    sample_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    original_filename: Mapped[str] = mapped_column(String(200), nullable=False)
    file_format: Mapped[str] = mapped_column(String(24), nullable=False)
    archive_storage_uri: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    byte_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    acquisition_date: Mapped[str] = mapped_column(String(32), nullable=False)
    license_or_sample_authorization: Mapped[str] = mapped_column(String(200), nullable=False)
    schema_documented: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    validation_status: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    sample_only_disclaimer: Mapped[str] = mapped_column(String(120), default="SAMPLE_VALIDATION_ONLY_NOT_FULL_ARCHIVE", nullable=False)
    rows_parsed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    valid_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    checks_summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    findings: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


# =====================================================================
# PHASE 16B: AUTOMATED MULTI-PROVIDER INTEGRATION & ACQUISITION ENGINE
# =====================================================================

class ProviderCredentialVault(Base):
    """Fernet-encrypted vendor credential store & 12-state lifecycle tracker (never returned plaintext via GET)."""
    __tablename__ = "provider_credential_vaults"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    provider_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    provider_state: Mapped[str] = mapped_column(String(48), default="NOT_CONFIGURED", nullable=False, index=True)
    configured_keys: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    masked_preview: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    encrypted_payload: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    license_approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    license_evidence_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    license_approved_by: Mapped[str | None] = mapped_column(String(160), nullable=True)
    sample_validated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class DataAcquisitionJob(Base):
    """Checkpointed, idempotent, cancellable multi-provider acquisition job ledger (Celery/async compatible)."""
    __tablename__ = "data_acquisition_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    job_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    dataset_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    job_mode: Mapped[str] = mapped_column(String(32), default="MANUAL", nullable=False)  # BACKFILL | INCREMENTAL_DAILY | MANUAL | SCHEDULED
    status: Mapped[str] = mapped_column(String(32), default="QUEUED", nullable=False, index=True)  # QUEUED | RUNNING | COMPLETED | FAILED | CANCELLED | BLOCKED_UNLICENSED | INTERRUPTED
    symbols: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    exchanges: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    timeframe: Mapped[str] = mapped_column(String(16), default="1d", nullable=False)
    date_start: Mapped[str] = mapped_column(String(32), nullable=False)
    date_end: Mapped[str] = mapped_column(String(32), nullable=False)
    progress_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    records_discovered: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_acquired: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_skipped_duplicate: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    checkpoint_state: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    celery_task_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    raw_archive_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    triggered_by: Mapped[str] = mapped_column(String(120), default="system", nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class UnifiedMarketBar(Base):
    """Unified multi-provider OHLCV/Intraday store retaining source attribution, ISIN & archive SHA ref."""
    __tablename__ = "unified_market_bars"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    original_source: Mapped[str] = mapped_column(String(80), nullable=False)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    original_symbol: Mapped[str] = mapped_column(String(48), nullable=False)
    normalized_symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    isin: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    exchange: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    timeframe: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    timestamp_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    open: Mapped[float] = mapped_column(Float, nullable=False)
    high: Mapped[float] = mapped_column(Float, nullable=False)
    low: Mapped[float] = mapped_column(Float, nullable=False)
    close: Mapped[float] = mapped_column(Float, nullable=False)
    volume: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    adjustment_methodology: Mapped[str] = mapped_column(String(64), default="UNADJUSTED_RAW", nullable=False)
    is_adjusted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    license_classification: Mapped[str] = mapped_column(String(48), nullable=False)
    data_freshness: Mapped[str] = mapped_column(String(32), default="DELAYED", nullable=False)
    verification_status: Mapped[str] = mapped_column(String(48), default="UNVERIFIED", nullable=False)
    raw_archive_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("provider_id", "exchange", "normalized_symbol", "timeframe", "timestamp_utc", name="uq_unified_bar_src"),
    )


class UnifiedCorporateFundamental(Base):
    """Unified corporate financial statements & fundamentals (e.g. CMIE Prowessdx / licensed EODHD)."""
    __tablename__ = "unified_corporate_fundamentals"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    security_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("security_master.id", ondelete="SET NULL"), nullable=True, index=True)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    isin: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    exchange: Mapped[str] = mapped_column(String(16), nullable=False)
    fiscal_period: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    statement_type: Mapped[str] = mapped_column(String(32), default="STANDALONE", nullable=False)
    metric_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    metric_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(16), default="INR", nullable=False)
    source_ref: Mapped[str] = mapped_column(String(160), nullable=False)
    raw_archive_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(48), default="UNVERIFIED", nullable=False)
    license_classification: Mapped[str] = mapped_column(String(48), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ProviderUsageCostLedger(Base):
    """Tracks API request volume, records acquired, rate-limit events & known/unknown subscription cost."""
    __tablename__ = "provider_usage_cost_ledgers"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    provider_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    requests_consumed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_requests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rate_limit_hits: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_acquired: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    known_monthly_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    cost_currency: Mapped[str] = mapped_column(String(16), default="INR", nullable=False)
    pricing_status: Mapped[str] = mapped_column(String(48), default="REQUIRES_VENDOR_CONFIRMATION", nullable=False)
    last_request_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class DelistedRecoveryRecord(Base):
    """Persisted Phase 16B per-entity delisted/merged/renamed historical recovery classification."""
    __tablename__ = "delisted_recovery_statuses"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    symbol: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    isin: Mapped[str | None] = mapped_column(String(32), nullable=True)
    exchange: Mapped[str] = mapped_column(String(16), default="NSE", nullable=False)
    lifecycle_status: Mapped[str] = mapped_column(String(32), nullable=False)
    recovery_status: Mapped[str] = mapped_column(String(48), nullable=False, index=True)  # VERIFIED_COMPLETE | VERIFIED_PARTIAL | PROVIDER_UNAVAILABLE | LICENSE_BLOCKED | NOT_FOUND | UNVERIFIED | SURVIVORSHIP_BIASED
    source_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    recovered_bars_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    recovered_date_start: Mapped[str | None] = mapped_column(String(32), nullable=True)
    recovered_date_end: Mapped[str | None] = mapped_column(String(32), nullable=True)
    survivor_substitution_prohibited: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


# =====================================================================
# PHASE 17A: LICENSE EVIDENCE & 15-STATE DATASET APPROVAL GOVERNANCE
# =====================================================================

class ProviderLicenseEvidence(Base):
    """Structured vendor licence attachment (separate from explicit owner approval)."""
    __tablename__ = "provider_license_evidences"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    evidence_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    product_name: Mapped[str] = mapped_column(String(160), nullable=False)
    license_document_ref: Mapped[str] = mapped_column(String(200), nullable=False)
    effective_date: Mapped[str] = mapped_column(String(32), nullable=False)
    expiry_date: Mapped[str] = mapped_column(String(32), nullable=False)
    permitted_exchanges: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    permitted_datasets: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    historical_data_rights: Mapped[str] = mapped_column(Text, nullable=False)
    internal_research_rights: Mapped[str] = mapped_column(Text, nullable=False)
    commercial_use_rights: Mapped[str] = mapped_column(Text, nullable=False)
    derived_data_rights: Mapped[str] = mapped_column(Text, nullable=False)
    storage_retention_terms: Mapped[str] = mapped_column(Text, nullable=False)
    redistribution_restrictions: Mapped[str] = mapped_column(Text, nullable=False)
    seat_user_restrictions: Mapped[str] = mapped_column(Text, nullable=False)
    review_status: Mapped[str] = mapped_column(String(48), default="PENDING_OWNER_APPROVAL", nullable=False, index=True)  # PENDING_OWNER_APPROVAL | APPROVED | REJECTED | EXPIRED
    submitted_by: Mapped[str] = mapped_column(String(160), nullable=False)
    approved_by: Mapped[str | None] = mapped_column(String(160), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class InstitutionalDatasetApproval(Base):
    """Strict 15-state research dataset approval & promotion ledger."""
    __tablename__ = "institutional_dataset_approvals"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    dataset_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    dataset_name: Mapped[str] = mapped_column(String(160), nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(48), nullable=False)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    snapshot_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    universe_definition: Mapped[str] = mapped_column(String(160), nullable=False)
    ca_methodology: Mapped[str] = mapped_column(String(120), nullable=False)
    lifecycle_state: Mapped[str] = mapped_column(String(48), default="NOT_CONFIGURED", nullable=False, index=True)
    pit_completeness_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    quality_gate_report: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    blockers: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    approved_by: Mapped[str | None] = mapped_column(String(160), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approval_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)






