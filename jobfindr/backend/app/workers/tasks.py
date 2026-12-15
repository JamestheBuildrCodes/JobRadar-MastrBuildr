import logging
import uuid
from datetime import datetime, timedelta, timezone
from celery.signals import task_failure
from sqlalchemy import delete, select, update
from ..config import settings
from ..connectors import TransientError
from ..db import SessionLocal
from ..models import (AuthToken, Application, Job, JobSource, RefreshSession, SourceItem, SourceScanRun, User)
from ..services import applications as apps, automation, cv, ingest, matching, notifications
from .celery_app import celery

log = logging.getLogger("app.worker")
now_utc = lambda: datetime.now(timezone.utc)

@task_failure.connect
def _on_failure(task_id=None, exception=None, sender=None, **kw):
    log.error("task failed", extra={"path": getattr(sender, "name", "?"), "request_id": task_id, "status": type(exception).__name__})

@celery.task(bind=True, name="app.scan_source", max_retries=3)
def scan_source(self, source_id: str, run_id: str | None = None):
    with SessionLocal() as db:
        try:
            run = ingest.run_scan(db, uuid.UUID(source_id), uuid.UUID(run_id) if run_id else None)
            return {"status": run.status if run else "skipped"}
        except TransientError as e:
            raise self.retry(exc=e, countdown=min(settings.retry_base_seconds * 2 ** self.request.retries, 900), args=[source_id, None])

@celery.task(name="app.dispatch_due_scans")
def dispatch_due_scans() -> int:
    now, queued = now_utc(), []
    with SessionLocal() as db:
        db.execute(update(SourceScanRun).where(SourceScanRun.status.in_(["queued", "running"]), SourceScanRun.started_at < now - timedelta(minutes=20))
                   .values(status="failed", error="Timed out or worker lost; will retry on the next schedule.", finished_at=now))
        due = db.scalars(select(JobSource).where(JobSource.status == "active", JobSource.next_scan_at <= now).limit(200).with_for_update(skip_locked=True)).all()
        for s in due:
            s.next_scan_at = now + timedelta(minutes=s.scan_interval_minutes)  # claim before enqueueing so two dispatchers cannot double-scan
            if not automation.flag(db, s.user_id, "auto_scan"):
                continue
            if db.scalar(select(SourceScanRun.id).where(SourceScanRun.source_id == s.id, SourceScanRun.status.in_(["queued", "running"]), SourceScanRun.started_at > now - timedelta(minutes=20))):
                continue  # a manual or earlier scan is already in flight
            run = SourceScanRun(source_id=s.id, user_id=s.user_id, status="queued", started_at=now)
            db.add(run); db.flush(); queued.append((str(s.id), str(run.id)))
        db.commit()
    for sid, rid in queued:
        scan_source.apply_async(args=[sid, rid], queue="scan")
    return len(queued)

@celery.task(name="app.parse_resume", autoretry_for=(OSError,), retry_backoff=True, max_retries=3)
def parse_resume(version_id: str):
    with SessionLocal() as db:
        cv.parse_version(db, uuid.UUID(version_id)); db.commit()

@celery.task(name="app.recompute_matches")
def recompute_matches(user_id: str) -> int:
    n = 0
    with SessionLocal() as db:
        user = db.get(User, uuid.UUID(user_id))
        if not user: return 0
        snap = matching.load_snapshot(db, user.id)
        ids = db.scalars(select(SourceItem.job_id).where(SourceItem.user_id == user.id, SourceItem.job_id.is_not(None)).distinct()).all()
        for job in db.scalars(select(Job).where(Job.id.in_(ids))):
            if matching.upsert_match(db, user, job, snap): n += 1
        db.commit()
    return n

@celery.task(name="app.prepare_application")
def prepare_application(application_id: str, user_id: str):
    with SessionLocal() as db:
        user, app = db.get(User, uuid.UUID(user_id)), db.get(Application, uuid.UUID(application_id))
        if user and app and app.user_id == user.id:
            out = apps.prepare(db, user, app); db.commit(); return out

@celery.task(name="app.deliver_notifications")
def deliver_notifications() -> int:
    with SessionLocal() as db:
        n = notifications.deliver_due(db); db.commit(); return n

@celery.task(name="app.maintenance")
def maintenance() -> dict:
    """Retention: expired auth tokens/sessions and stale raw source text are removed."""
    now = now_utc()
    with SessionLocal() as db:
        a = db.execute(delete(AuthToken).where(AuthToken.expires_at < now - timedelta(days=7))).rowcount
        b = db.execute(delete(RefreshSession).where(RefreshSession.expires_at < now - timedelta(days=7))).rowcount
        c = db.execute(update(SourceItem).where(SourceItem.created_at < now - timedelta(days=settings.raw_item_retention_days), SourceItem.raw_text != "").values(raw_text="")).rowcount
        db.commit()
    return {"auth_tokens": a, "sessions": b, "raw_items_trimmed": c}
