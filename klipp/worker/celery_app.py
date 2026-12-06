"""Celery-applikasjonen."""

from __future__ import annotations

from celery import Celery
from celery.signals import setup_logging

from core.config import get_settings
from core.logging import configure_logging


def make_celery() -> Celery:
    settings = get_settings()
    app = Celery("klipp", broker=settings.redis_url, include=["worker.tasks"])
    app.conf.update(
        task_ignore_result=True,
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        task_always_eager=settings.celery_always_eager,
        task_eager_propagates=False,
        task_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        broker_connection_retry_on_startup=True,
        worker_concurrency=settings.celery_concurrency,
        # Prioritert kø med Redis: 0 behandles først. Jobber uten prioritet får 5.
        broker_transport_options={
            "priority_steps": list(range(10)),
            "sep": ":",
            "queue_order_strategy": "priority",
        },
        task_default_priority=5,
        beat_schedule={
            "cleanup-expired-jobs": {"task": "klipp.cleanup_expired", "schedule": 3600.0},
        },
    )
    return app


@setup_logging.connect
def _setup_logging(**_: object) -> None:
    configure_logging(get_settings().log_level)


celery_app = make_celery()
