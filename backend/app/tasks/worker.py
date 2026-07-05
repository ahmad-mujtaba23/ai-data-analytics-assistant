"""Celery application — Phase 1 async upload processing."""

from celery import Celery

from app.core.config import settings

celery_app = Celery("ai_analytics", broker=settings.CELERY_BROKER_URL or None)

celery_app.conf.update(
    task_ignore_result=True,
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    broker_connection_retry_on_startup=True,
    task_always_eager=settings.CELERY_TASK_ALWAYS_EAGER,
    task_eager_propagates=settings.CELERY_TASK_ALWAYS_EAGER,
)

celery_app.autodiscover_tasks(["app.tasks"])

# Register task modules when the worker imports this package.
import app.tasks.process_upload  # noqa: E402, F401