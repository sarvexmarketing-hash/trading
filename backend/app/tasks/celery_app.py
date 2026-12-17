"""Celery application configuration & periodic beat schedule."""

try:
    from celery import Celery
    from celery.schedules import crontab
except ImportError:  # pragma: no cover - slim serverless fallback without Celery broker
    class _StubControl:
        def inspect(self, timeout: float = 0.4):
            return None

    class _StubCelery:
        def __init__(self, *args, **kwargs):
            self.conf = {}
            self.control = _StubControl()

        def task(self, *args, **kwargs):
            def decorator(fn):
                return fn
            return decorator

    Celery = _StubCelery  # type: ignore

    def crontab(*args, **kwargs):
        return {}

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "aegisquant",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.tasks.jobs"],
)

celery_app.conf.update(
    timezone="Asia/Kolkata",
    enable_utc=True,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    beat_schedule={
        "ingest-market-data-every-15m": {
            "task": "app.tasks.jobs.scheduled_market_ingestion",
            "schedule": crontab(minute="*/15"),
        },
        "evaluate-matured-predictions-hourly": {
            "task": "app.tasks.jobs.scheduled_prediction_maturity_check",
            "schedule": crontab(minute="5"),
        },
        "sync-licensed-providers-eod": {
            "task": "app.tasks.jobs.scheduled_incremental_provider_sync",
            "schedule": crontab(hour="18", minute="30"),
        },
    },
)
