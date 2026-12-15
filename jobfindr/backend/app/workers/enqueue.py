from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..errors import AppError
from ..models import JobSource, SourceScanRun
from . import tasks

def _safe(fn, *a, **kw):
    """Call apply_async. Broker/connection failures become a clean 503. In eager mode (no worker) the task runs inline, so a
    retry/transient failure that was already recorded on the scan run must not look like a queue outage."""
    from celery.exceptions import Retry
    from ..connectors import TransientError
    try:
        return fn(*a, **kw)
    except (Retry, TransientError):
        return None
    except AppError:
        raise
    except Exception as e:
        if e.__class__.__module__.startswith(("kombu", "redis")) or isinstance(e, OSError):
            raise AppError(503, "queue_unavailable", "The background worker queue is unavailable. Try again shortly.")
        raise

def enqueue_scan(db: Session, source: JobSource) -> SourceScanRun:
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=20)
    busy = db.scalar(select(SourceScanRun.id).where(SourceScanRun.source_id == source.id, SourceScanRun.status.in_(["queued", "running"]), SourceScanRun.started_at > cutoff))
    if busy:
        raise AppError(409, "scan_in_progress", "A scan for this source is already running.")
    run = SourceScanRun(source_id=source.id, user_id=source.user_id, status="queued", started_at=datetime.now(timezone.utc))
    db.add(run); db.commit()
    try:
        res = _safe(tasks.scan_source.apply_async, args=[str(source.id), str(run.id)], queue="scan")
        run.task_id = getattr(res, "id", "") or ""
    except AppError:
        run.status, run.error, run.finished_at = "failed", "queue unavailable", datetime.now(timezone.utc)
        db.commit(); raise
    db.commit(); db.refresh(run)
    return run

def enqueue_parse(version_id) -> None:
    _safe(tasks.parse_resume.apply_async, args=[str(version_id)], queue="critical")

def enqueue_recompute(user_id) -> None:
    _safe(tasks.recompute_matches.apply_async, args=[str(user_id)], queue="ai")

def enqueue_prepare(application_id, user_id) -> None:
    _safe(tasks.prepare_application.apply_async, args=[str(application_id), str(user_id)], queue="ai")
