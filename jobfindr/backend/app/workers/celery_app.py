from celery import Celery
from celery.schedules import crontab
from kombu import Queue
from ..config import settings

celery = Celery("jobfindr", broker=settings.redis_url, backend=settings.redis_url, include=["app.workers.tasks"])
celery.conf.update(
    task_always_eager=settings.celery_task_always_eager, task_eager_propagates=True,
    task_queues=[Queue("critical"), Queue("default"), Queue("scan"), Queue("ai")], task_default_queue="default",
    task_routes={"app.parse_resume": {"queue": "critical"}, "app.deliver_notifications": {"queue": "critical"}, "app.scan_source": {"queue": "scan"},
                 "app.dispatch_due_scans": {"queue": "critical"}, "app.recompute_matches": {"queue": "ai"}, "app.prepare_application": {"queue": "ai"}},
    task_acks_late=True, task_reject_on_worker_lost=True, worker_prefetch_multiplier=1, task_time_limit=330, task_soft_time_limit=300,
    broker_connection_retry_on_startup=True, result_expires=3600, timezone="UTC", enable_utc=True,
    beat_schedule={
        "dispatch-due-scans": {"task": "app.dispatch_due_scans", "schedule": 60.0},
        "deliver-notifications": {"task": "app.deliver_notifications", "schedule": 300.0},
        "maintenance": {"task": "app.maintenance", "schedule": crontab(hour=3, minute=15)},
    },
)
