"""Bootstrap script to seed instruments, historical candles, news, and initial trained ML models."""

from sqlalchemy import select

from app.core.logging import configure_logging, get_logger
from app.core.security import hash_password
from app.db.base import Base
from app.db.models import Exchange, Stock, User
from app.db.session import SessionLocal, engine
from app.db.timescale import setup_timescaledb
from app.market_data.base import DataFreshness
from app.market_data.ingestion import ingest_stock_history, seed_exchanges_and_instruments
from app.ml.registry import run_prediction_inference
from app.news.service import seed_and_score_demo_news
from app.paper_trading.engine import get_or_create_portfolio, get_user_risk_policy
from app.signals.generator import generate_trading_signal
from app.api.v1.helpers import load_candles_df

configure_logging()
logger = get_logger(__name__)


def run_bootstrap() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        setup_timescaledb(db)
        seed_info = seed_exchanges_and_instruments(db)
        logger.info(f"Seeded universe: {seed_info}")

        news_count = seed_and_score_demo_news(db)
        logger.info(f"Seeded demo news items: {news_count}")

        # Seed demo trader user for local exploration (standard RBAC role='trader')
        demo_email = "trader@aegisquant.in"
        user = db.execute(select(User).where(User.email == demo_email)).scalar_one_or_none()
        if user is None:
            user = User(
                email=demo_email,
                full_name="Demo Quantitative Trader",
                hashed_password=hash_password("AegisQuant#2026"),
                role="trader",
            )
            db.add(user)
            db.flush()
            get_or_create_portfolio(db, user.id)
            get_user_risk_policy(db, user.id)
            db.commit()
            logger.info(f"Created demo trader user: {demo_email}")

        # Ingest daily candles for all active instruments
        rows = db.execute(
            select(Stock, Exchange)
            .join(Exchange, Stock.exchange_id == Exchange.id)
            .where(Stock.is_active == True)  # noqa: E712
        ).all()
        for stk, exch in rows:
            ingest_stock_history(db, stk, exch.code, timeframe="1d", lookback_days=750)
        logger.info(f"Ingested 1d candles for {len(rows)} instruments.")

        # Train & generate initial predictions/signals for flagship NIFTY symbols
        flagship = ["NIFTY50", "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "TATAMOTORS", "HAL"]
        for sym in flagship:
            row = db.execute(
                select(Stock, Exchange)
                .join(Exchange, Stock.exchange_id == Exchange.id)
                .where(Stock.symbol == sym, Exchange.code == "NSE")
            ).first()
            if row:
                stk, exch = row
                df, freshness = load_candles_df(db, stk, exch.code, timeframe="1d", limit=500)
                if len(df) >= 150:
                    pred = run_prediction_inference(
                        db, stk, df, horizon="1d", data_freshness=DataFreshness(freshness), persist=True
                    )
                    generate_trading_signal(db, stk, pred, persist=True)
                    logger.info(f"Trained & generated signal for {sym}: {pred['predicted_direction']} ({pred['prob_up']})")
    finally:
        db.close()


if __name__ == "__main__":
    run_bootstrap()
