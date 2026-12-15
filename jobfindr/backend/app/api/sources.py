import re
import uuid
from typing import Literal, Optional
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from ..audit import audit
from ..config import settings
from ..connectors import telegram as tg
from ..connectors.rss import discover_feeds, parse_feed
from ..deps import CurrentUser, DB, owned, page_params
from ..errors import AppError
from .. import net
from ..models import Job, JobSource, SourceItem, SourceScanRun
from ..ratelimit import limiter
from ..services import usage
from ..workers.enqueue import enqueue_scan

router = APIRouter(prefix="/sources", tags=["sources"])
HANDLE = re.compile(r"^@?[A-Za-z][A-Za-z0-9_]{4,31}$")
TOKEN = re.compile(r"^[A-Za-z0-9_-]{2,80}$")

class SourceIn(BaseModel):
    kind: Literal["rss", "website", "ats", "telegram"]
    name: str = Field(min_length=2, max_length=200)
    location: str = Field(min_length=2, max_length=500)  # URL, ATS board token or Telegram handle
    scan_interval_minutes: int = Field(60, ge=1, le=10080)
    config: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check(self):
        self.name, self.location = self.name.strip(), self.location.strip()
        if self.kind == "telegram" and not HANDLE.match(self.location):
            raise ValueError("Telegram sources need a public channel handle such as @channel_name.")
        if self.kind == "ats":
            if self.config.get("provider") not in ("greenhouse", "lever") or not TOKEN.match(self.location):
                raise ValueError("ATS sources need config.provider (greenhouse or lever) and a board token.")
        if self.kind in ("rss", "website") and not re.match(r"^https?://\S+\.\S+", self.location):
            raise ValueError("Enter a valid http(s) URL.")
        if self.kind == "website" and not isinstance(self.config.get("link_selector", ""), str):
            raise ValueError("link_selector must be a CSS selector string.")
        return self

class SourcePatch(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=200)
    scan_interval_minutes: Optional[int] = Field(None, ge=1, le=10080)
    config: Optional[dict] = None

class ValidateIn(BaseModel):
    url: str = Field(max_length=500)

def out(s: JobSource) -> dict:
    d = {c.name: getattr(s, c.name) for c in s.__table__.columns if c.name not in ("user_id", "config")}
    d["config"] = s.config
    if s.kind == "telegram": d["ingestion_available"] = tg.available()
    return d

@router.post("", status_code=201)
def create(body: SourceIn, request: Request, user: CurrentUser, db: DB):
    usage.check_limit(db, user, "sources")
    interval = max(body.scan_interval_minutes, settings.scan_min_interval_minutes)
    if body.kind in ("rss", "website"):
        try: net.assert_public_url(body.location)
        except net.FetchError as e: raise AppError(422, "blocked_url", str(e))
    from datetime import datetime, timezone
    s = JobSource(user_id=user.id, kind=body.kind, name=body.name, location=body.location, config=body.config, scan_interval_minutes=interval,
                  next_scan_at=datetime.now(timezone.utc))
    try:
        with db.begin_nested():
            db.add(s); db.flush()
    except IntegrityError:
        raise AppError(409, "duplicate", "You already added this source.")
    audit(db, user.id, "source.created", request, "source", s.id, kind=body.kind)
    db.commit()
    return out(s)

@router.get("")
def list_(user: CurrentUser, db: DB):
    return [out(s) for s in db.scalars(select(JobSource).where(JobSource.user_id == user.id).order_by(JobSource.created_at))]

@router.post("/validate", dependencies=[Depends(limiter("validate-source", 20, 300))])
def validate(body: ValidateIn, user: CurrentUser):
    """Check a feed URL (or discover feeds on a page) before saving it."""
    try:
        data, ctype, final = net.safe_get(body.url, accept="application/rss+xml, application/atom+xml, text/html")
    except net.FetchError as e:
        raise AppError(422, "fetch_failed", str(e))
    try:
        items = parse_feed(data)
        return {"valid": True, "type": "feed", "entries": len(items), "sample": [i.title for i in items[:3]], "feeds": [final]}
    except net.FetchError:
        feeds = discover_feeds(data.decode("utf-8", "ignore"), final)
        return {"valid": bool(feeds), "type": "page", "entries": 0, "sample": [], "feeds": feeds[:5]}

@router.get("/{source_id}")
def read(source_id: uuid.UUID, user: CurrentUser, db: DB):
    return out(owned(db, JobSource, source_id, user, "Source"))

@router.patch("/{source_id}")
def patch(source_id: uuid.UUID, body: SourcePatch, user: CurrentUser, db: DB):
    s = owned(db, JobSource, source_id, user, "Source")
    if body.name: s.name = body.name.strip()
    if body.scan_interval_minutes: s.scan_interval_minutes = max(body.scan_interval_minutes, settings.scan_min_interval_minutes)
    if body.config is not None: s.config = {**s.config, **body.config}
    db.commit()
    return out(s)

@router.post("/{source_id}/pause")
def pause(source_id: uuid.UUID, user: CurrentUser, db: DB):
    s = owned(db, JobSource, source_id, user, "Source"); s.status = "paused"; db.commit(); return out(s)

@router.post("/{source_id}/resume")
def resume(source_id: uuid.UUID, user: CurrentUser, db: DB):
    from datetime import datetime, timezone
    s = owned(db, JobSource, source_id, user, "Source")
    s.status, s.consecutive_failures, s.last_error, s.next_scan_at = "active", 0, "", datetime.now(timezone.utc)
    db.commit(); return out(s)

@router.delete("/{source_id}", status_code=204)
def delete(source_id: uuid.UUID, request: Request, user: CurrentUser, db: DB):
    s = owned(db, JobSource, source_id, user, "Source")
    audit(db, user.id, "source.deleted", request, "source", s.id)
    db.delete(s); db.commit()

@router.post("/{source_id}/scan", status_code=202, dependencies=[Depends(limiter("scan", 30, 300))])
def scan(source_id: uuid.UUID, user: CurrentUser, db: DB):
    s = owned(db, JobSource, source_id, user, "Source")
    if s.status == "paused": raise AppError(409, "source_paused", "Resume this source before scanning.")
    run = enqueue_scan(db, s)
    return {"queued": True, "run_id": run.id, "status": run.status}

@router.get("/{source_id}/runs")
def runs(source_id: uuid.UUID, user: CurrentUser, db: DB):
    s = owned(db, JobSource, source_id, user, "Source")
    return [{c.name: getattr(r, c.name) for c in r.__table__.columns if c.name not in ("user_id",)}
            for r in db.scalars(select(SourceScanRun).where(SourceScanRun.source_id == s.id).order_by(SourceScanRun.started_at.desc()).limit(30))]

@router.get("/{source_id}/jobs")
def jobs(source_id: uuid.UUID, user: CurrentUser, db: DB, limit: int = 25, offset: int = 0):
    s = owned(db, JobSource, source_id, user, "Source")
    limit, offset = page_params(limit, offset)
    ids = select(SourceItem.job_id).where(SourceItem.source_id == s.id, SourceItem.job_id.is_not(None))
    total = db.scalar(select(func.count()).select_from(Job).where(Job.id.in_(ids))) or 0
    rows = db.scalars(select(Job).where(Job.id.in_(ids)).order_by(Job.first_seen_at.desc()).limit(limit).offset(offset))
    return {"total": total, "items": [{"id": j.id, "title": j.title, "company": j.company, "location": j.location, "work_mode": j.work_mode} for j in rows]}
