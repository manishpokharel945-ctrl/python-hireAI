"""Celery application configuration."""

from celery import Celery
from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "socialpilot",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "check-social-connections-health-daily": {
            "task": "app.workers.tasks.check_social_connections_health",
            "schedule": 86400.0,  # Daily
        },
        "process-scheduled-content-every-minute": {
            "task": "app.workers.tasks.process_due_scheduled_posts",
            "schedule": 60.0,
        },
        "sync-platform-insights-hourly": {
            "task": "app.workers.tasks.sync_platform_insights",
            "schedule": 3600.0,
        },
    },
)

celery_app.autodiscover_tasks(["app.workers"])
