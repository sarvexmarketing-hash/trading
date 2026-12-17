"""Background Celery jobs for market ingestion, indicator refresh, and prediction maturity."""

from sqlalchemy import select

from app.core.logging import get_logger
from app.db.models import DataAcquisitionJob, Exchange, ProviderCredentialVault, Stock
from app.db.session import SessionLocal
from app.market_data.ingestion import ingest_stock_history
from app.market_data.institutional.acquisition_engine import execute_acquisition_job, start_acquisition_job
from app.ml.maturity import evaluate_matured_predictions
from app.tasks.celery_app import celery_app

logger = get_logger(__name__)


@celery_app.task(name="app.tasks.jobs.scheduled_market_ingestion")
def scheduled_market_ingestion() -> dict:
    db = SessionLocal()
    ingested_total = 0
    try:
        rows = db.execute(
            select(Stock, Exchange)
            .join(Exchange, Stock.exchange_id == Exchange.id)
            .where(Stock.is_active == True)  # noqa: E712
        ).all()
        for stock, exch in rows:
            count, _ = ingest_stock_history(db, stock, exch.code, timeframe="1d", lookback_days=365)
            ingested_total += count
        logger.info(f"Scheduled ingestion complete: {ingested_total} candle records synced.")
        return {"stocks_processed": len(rows), "candles_synced": ingested_total}
    finally:
        db.close()


@celery_app.task(name="app.tasks.jobs.scheduled_prediction_maturity_check")
def scheduled_prediction_maturity_check() -> dict:
    db = SessionLocal()
    try:
        res = evaluate_matured_predictions(db)
        logger.info(f"Prediction maturity evaluation complete: {res}")
        return res
    finally:
        db.close()


@celery_app.task(name="app.tasks.jobs.run_institutional_acquisition_job")
def run_institutional_acquisition_job(job_id: str) -> dict:
    db = SessionLocal()
    try:
        return execute_acquisition_job(db, job_id)
    finally:
        db.close()


@celery_app.task(name="app.tasks.jobs.scheduled_incremental_provider_sync")
def scheduled_incremental_provider_sync() -> dict:
    """Periodic sync across ONLY license-approved and ingestion-enabled providers."""
    db = SessionLocal()
    triggered: list[dict] = []
    try:
        vaults = db.execute(
            select(ProviderCredentialVault).where(
                ProviderCredentialVault.license_approved == True,  # noqa: E712
                ProviderCredentialVault.provider_state == "INGESTION_ENABLED",
            )
        ).scalars().all()
        for v in vaults:
            res = start_acquisition_job(
                db,
                provider_id=v.provider_id,
                dataset_type="HISTORICAL_OHLCV",
                job_mode="SCHEDULED",
                triggered_by="celery_beat",
                execute_now=True,
            )
            triggered.append({"provider_id": v.provider_id, "job_id": res["job_id"], "status": res["status"]})
        return {"providers_synced": len(triggered), "jobs": triggered}
    finally:
        db.close()


def dispatch_acquisition_background(job_id: str) -> str:
    """Use Celery worker if active, else execute asynchronously via fresh DB daemon thread without blocking API."""
    try:
        insp = celery_app.control.inspect(timeout=0.4)
        if insp and insp.ping():
            async_res = run_institutional_acquisition_job.delay(job_id)
            return f"celery:{async_res.id}"
    except Exception:
        pass

    import threading
    t = threading.Thread(target=run_institutional_acquisition_job, args=(job_id,), daemon=True)
    t.start()
    return f"thread:{t.name}"
