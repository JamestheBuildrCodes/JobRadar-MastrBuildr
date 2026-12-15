"""Source scanning pipeline: collect -> classify/extract -> normalise -> validate -> dedupe -> save -> match -> notify."""
import hashlib
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..ai.tasks import refine_candidate
from ..config import settings
from ..connectors import ConnectorUnavailable, RawItem, TransientError, get_connector
from ..models import Job, JobSkill, JobSource, SourceItem, SourceScanRun, User
from . import notifications, pipeline
from .dedupe import find_duplicate, fingerprint, merge_into, norm_company, normalize_url
from .extract import extract_candidate, validate_candidate

log = logging.getLogger("app.ingest")

def utc() -> datetime: return datetime.now(timezone.utc)

def create_job(db: Session, source: JobSource, cand, now: datetime) -> Job:
    canon = normalize_url(cand.source_url) or None
    if source.kind == "website" and not (source.config or {}).get("link_selector") and canon == normalize_url(source.location):
        canon = None  # many postings can share one listing-page URL
    job = Job(title=cand.title, company=cand.company, company_norm=norm_company(cand.company), fingerprint=fingerprint(cand.company, cand.title, cand.location, cand.work_mode),
              canonical_url=canon, application_url=cand.application_url, description=cand.description, responsibilities=cand.responsibilities, requirements=cand.requirements,
              experience_min_years=cand.experience_min_years, seniority=cand.seniority, location=cand.location, country=cand.country, work_mode=cand.work_mode,
              employment_type=cand.employment_type, salary_min=cand.salary_min, salary_max=cand.salary_max, salary_currency=cand.salary_currency, salary_period=cand.salary_period,
              category=cand.category, deadline=cand.deadline, published_at=cand.published_at, first_seen_at=now, extraction_method=cand.method)
    db.add(job); db.flush()
    for s in cand.skills:
        db.add(JobSkill(job_id=job.id, name=s, normalized_name=s.lower()))
    db.flush()
    return job

def process_item(db: Session, source: JobSource, user: User, raw: RawItem, now: datetime) -> tuple[str, bool]:
    """Returns (status, new_item). Safe to call repeatedly: unchanged content is skipped."""
    h = hashlib.sha256(f"{raw.title}\n{raw.text}".encode()).hexdigest()
    item = db.scalar(select(SourceItem).where(SourceItem.source_id == source.id, SourceItem.external_id == raw.external_id))
    if item is not None and item.content_hash == h:
        return "unchanged", False
    new = item is None
    if new:
        item = SourceItem(source_id=source.id, user_id=source.user_id, external_id=raw.external_id, url=raw.url[:1000], title=raw.title[:500], content_hash=h)
        db.add(item)
    item.raw_text, item.content_hash, item.published_at = raw.text[:30000], h, raw.published_at
    cand = extract_candidate(raw)
    if cand is None:
        item.status = "not_job"; return "not_job", new
    errs = validate_candidate(cand)
    if errs:
        item.status, item.error = "invalid", "; ".join(errs)[:300]; return "invalid", new
    refine_candidate(db, user, cand, raw.text)
    dup = find_duplicate(db, cand)
    if dup is not None:
        merge_into(dup, cand); job, item.status, created = dup, "duplicate", False
    else:
        try:
            with db.begin_nested():
                job = create_job(db, source, cand, now)
            item.status, created = "job", True
        except IntegrityError:  # lost a race with another worker: it exists now
            job = find_duplicate(db, cand)
            if job is None: item.status, item.error = "failed", "could not save job"; return "failed", new
            merge_into(job, cand); item.status, created = "duplicate", False
    item.job_id = job.id
    db.flush()
    pipeline.after_job_linked(db, source.user_id, job)
    return ("job_created" if created else "duplicate"), new

def _fail(db: Session, source: JobSource, run: SourceScanRun, err: str, now: datetime, permanent: bool = False) -> None:
    run.status, run.error, run.finished_at = "failed", err[:500], now
    source.consecutive_failures += 1
    source.last_error, source.last_scan_at = err[:500], now
    source.next_scan_at = now + timedelta(minutes=min(source.scan_interval_minutes * 2 ** source.consecutive_failures, 1440))
    if permanent or source.consecutive_failures >= settings.source_error_threshold:
        source.status = "error"
        notifications.notify(db, source.user_id, "source_error", f"Source needs attention: {source.name}", err[:300], "/sources", f"source-error:{source.id}:{now.date()}")

def run_scan(db: Session, source_id, run_id=None, now: Optional[datetime] = None, connector=None) -> Optional[SourceScanRun]:
    now = now or utc()
    source = db.scalar(select(JobSource).where(JobSource.id == source_id).with_for_update())
    if source is None or source.status == "paused":
        return None
    run = db.get(SourceScanRun, run_id) if run_id else None
    if run is None:
        run = SourceScanRun(source_id=source.id, user_id=source.user_id, started_at=now)
        db.add(run)
    run.status, run.started_at = "running", now
    db.commit()
    user = db.get(User, source.user_id)
    try:
        items = (connector or get_connector(source.kind)).fetch(source)
    except ConnectorUnavailable as e:
        _fail(db, source, run, str(e), now, permanent=True); db.commit(); return run
    except TransientError as e:
        _fail(db, source, run, f"Temporary problem: {e}", now); db.commit(); raise
    except Exception as e:
        log.warning("scan failed for source %s: %s", source.id, e)
        _fail(db, source, run, str(e) or e.__class__.__name__, now); db.commit(); return run
    run.items_seen = len(items)
    for raw in items:
        try:
            with db.begin_nested():
                status, new = process_item(db, source, user, raw, now)
            run.items_new += int(new)
            run.jobs_created += int(status == "job_created")
            run.jobs_linked += int(status in ("job_created", "duplicate"))
        except Exception:
            log.exception("item failed (source %s)", source.id)  # one bad item must not sink the scan
    source.last_scan_at = source.last_success_at = now
    source.consecutive_failures, source.last_error = 0, ""
    if source.status == "error": source.status = "active"
    source.next_scan_at = now + timedelta(minutes=source.scan_interval_minutes)
    source.jobs_found = db.scalar(select(func.count(func.distinct(SourceItem.job_id))).where(SourceItem.source_id == source.id, SourceItem.job_id.is_not(None))) or 0
    run.status, run.finished_at = "succeeded", utc()
    db.commit()
    return run
