"""Celery application configuration for async AI, knowledge indexing, SLA, and notifications."""

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "supportpilot",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_always_eager=settings.celery_task_always_eager,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "scan-sla-breaches-every-minute": {
            "task": "app.workers.tasks.scan_sla_breaches_task",
            "schedule": 60.0,
        },
    },
)
