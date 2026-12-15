import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlsplit
from fastapi import APIRouter, Depends, Request
from pydantic import AnyHttpUrl, BaseModel, Field
from sqlalchemy import and_, func, or_, select
from ..deps import CurrentUser, DB, page_params
from ..errors import AppError, not_found
from .. import net
from ..models import DismissedJob, Job, JobMatch, JobSkill, JobSource, SavedJob, SourceItem
from ..ratelimit import limiter
from ..services import usage
from ..services.dedupe import jaccard, title_tokens
from ..workers.enqueue import enqueue_scan

router = APIRouter(tags=["jobs"])

class SaveIn(BaseModel):
    interested: Optional[bool] = None
    note: Optional[str] = Field(None, max_length=4000)

class DismissIn(BaseModel):
    reason: str = Field("", max_length=200)

class SubmitUrlIn(BaseModel):
    url: AnyHttpUrl

def seen_subq(user_id):
    return (select(SourceItem.job_id.label("job_id"), func.min(SourceItem.created_at).label("seen"))
            .where(SourceItem.user_id == user_id, SourceItem.job_id.is_not(None)).group_by(SourceItem.job_id).subquery())

def job_dict(j: Job, extra: Optional[dict] = None) -> dict:
    d = {c.name: getattr(j, c.name) for c in j.__table__.columns if c.name not in ("fingerprint", "company_norm", "canonical_url")}
    return {**d, **(extra or {})}

def states(db, user_id, ids: list) -> dict:
    saved = {s.job_id: s for s in db.scalars(select(SavedJob).where(SavedJob.user_id == user_id, SavedJob.job_id.in_(ids)))}
    dismissed = set(db.scalars(select(DismissedJob.job_id).where(DismissedJob.user_id == user_id, DismissedJob.job_id.in_(ids))))
    matches = {m.job_id: m for m in db.scalars(select(JobMatch).where(JobMatch.user_id == user_id, JobMatch.job_id.in_(ids)))}
    srcs: dict = {}
    for jid, sid, name, kind in db.execute(select(SourceItem.job_id, JobSource.id, JobSource.name, JobSource.kind).join(JobSource, JobSource.id == SourceItem.source_id)
                                           .where(SourceItem.user_id == user_id, SourceItem.job_id.in_(ids)).distinct()):
        srcs.setdefault(jid, []).append({"id": sid, "name": name, "kind": kind})
    out = {}
    for i in ids:
        s, m = saved.get(i), matches.get(i)
        out[i] = {"saved": s is not None, "interested": bool(s and s.interested), "note": s.note if s else "", "dismissed": i in dismissed,
                  "match": {"score": m.score, "category": m.category} if m else None, "sources": srcs.get(i, [])}
    return out

def visible_job(db, user, job_id) -> Job:
    j = db.scalar(select(Job).where(Job.id == job_id, Job.id.in_(select(SourceItem.job_id).where(SourceItem.user_id == user.id, SourceItem.job_id.is_not(None)))))
    if j is None: raise not_found("Job")
    return j

@router.get("/jobs")
def list_jobs(user: CurrentUser, db: DB, q: Optional[str] = None, category: Optional[str] = None, work_mode: Optional[str] = None, remote_only: bool = False,
              employment_type: Optional[str] = None, seniority: Optional[str] = None, country: Optional[str] = None, location: Optional[str] = None,
              min_salary: Optional[int] = None, source_id: Optional[uuid.UUID] = None, discovered_since: Optional[datetime] = None,
              saved_only: bool = False, include_dismissed: bool = False, min_score: Optional[int] = None,
              sort: str = "newest", limit: int = 25, offset: int = 0):
    limit, offset = page_params(limit, offset)
    seen = seen_subq(user.id)
    stmt = (select(Job, JobMatch.score).join(seen, seen.c.job_id == Job.id)
            .outerjoin(JobMatch, and_(JobMatch.job_id == Job.id, JobMatch.user_id == user.id)))
    if q:
        like = f"%{q.strip()}%"; stmt = stmt.where(or_(Job.title.ilike(like), Job.company.ilike(like), Job.description.ilike(like)))
    for col, val in ((Job.category, category), (Job.work_mode, work_mode), (Job.employment_type, employment_type), (Job.seniority, seniority), (Job.country, country)):
        if val: stmt = stmt.where(col == val)
    if remote_only: stmt = stmt.where(Job.work_mode == "remote")
    if location: stmt = stmt.where(Job.location.ilike(f"%{location}%"))
    if min_salary: stmt = stmt.where(Job.salary_max >= min_salary)  # unknown salaries are excluded only when a salary filter is set
    if min_score is not None: stmt = stmt.where(JobMatch.score >= min_score)
    if discovered_since: stmt = stmt.where(seen.c.seen >= discovered_since)
    if source_id: stmt = stmt.where(Job.id.in_(select(SourceItem.job_id).where(SourceItem.source_id == source_id, SourceItem.user_id == user.id)))
    if saved_only: stmt = stmt.where(Job.id.in_(select(SavedJob.job_id).where(SavedJob.user_id == user.id)))
    if not include_dismissed: stmt = stmt.where(~Job.id.in_(select(DismissedJob.job_id).where(DismissedJob.user_id == user.id)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    order = {"match": [JobMatch.score.desc().nullslast()], "salary": [Job.salary_max.desc().nullslast()], "newest": [seen.c.seen.desc()]}.get(sort, [seen.c.seen.desc()])
    rows = db.execute(stmt.order_by(*order, Job.id).limit(limit).offset(offset)).all()
    st = states(db, user.id, [r[0].id for r in rows])
    return {"total": total, "limit": limit, "offset": offset, "items": [job_dict(j, st[j.id]) for j, _ in rows]}

@router.get("/jobs/{job_id}")
def get_job(job_id: uuid.UUID, user: CurrentUser, db: DB):
    j = visible_job(db, user, job_id)
    skills = [s for s in db.scalars(select(JobSkill.name).where(JobSkill.job_id == j.id))]
    return job_dict(j, {**states(db, user.id, [j.id])[j.id], "skills": sorted(skills)})

@router.post("/jobs/{job_id}/save")
def save(job_id: uuid.UUID, user: CurrentUser, db: DB, body: SaveIn = SaveIn()):
    j = visible_job(db, user, job_id)
    s = db.scalar(select(SavedJob).where(SavedJob.user_id == user.id, SavedJob.job_id == j.id))
    if s is None:
        s = SavedJob(user_id=user.id, job_id=j.id); db.add(s)
    if body.interested is not None: s.interested = body.interested
    if body.note is not None: s.note = body.note
    db.commit()
    return {"saved": True, "interested": s.interested, "note": s.note}

@router.delete("/jobs/{job_id}/save", status_code=204)
def unsave(job_id: uuid.UUID, user: CurrentUser, db: DB):
    visible_job(db, user, job_id)
    s = db.scalar(select(SavedJob).where(SavedJob.user_id == user.id, SavedJob.job_id == job_id))
    if s: db.delete(s); db.commit()

@router.post("/jobs/{job_id}/dismiss", status_code=201)
def dismiss(job_id: uuid.UUID, user: CurrentUser, db: DB, body: DismissIn = DismissIn()):
    j = visible_job(db, user, job_id)
    if not db.scalar(select(DismissedJob.id).where(DismissedJob.user_id == user.id, DismissedJob.job_id == j.id)):
        db.add(DismissedJob(user_id=user.id, job_id=j.id, reason=body.reason)); db.commit()
    return {"dismissed": True}

@router.delete("/jobs/{job_id}/dismiss", status_code=204)
def undismiss(job_id: uuid.UUID, user: CurrentUser, db: DB):
    d = db.scalar(select(DismissedJob).where(DismissedJob.user_id == user.id, DismissedJob.job_id == job_id))
    if d: db.delete(d); db.commit()

@router.get("/jobs/{job_id}/similar")
def similar(job_id: uuid.UUID, user: CurrentUser, db: DB):
    j = visible_job(db, user, job_id)
    seen = seen_subq(user.id)
    pool = db.scalars(select(Job).join(seen, seen.c.job_id == Job.id).where(Job.id != j.id, or_(Job.category == j.category, Job.company_norm == j.company_norm)).limit(200)).all()
    t = title_tokens(j.title)
    top = sorted(pool, key=lambda o: jaccard(t, title_tokens(o.title)), reverse=True)[:5]
    return [{"id": o.id, "title": o.title, "company": o.company, "location": o.location, "similarity": round(jaccard(t, title_tokens(o.title)), 2)} for o in top]

@router.post("/jobs/submit-url", status_code=202, dependencies=[Depends(limiter("submit-url", 20, 300))])
def submit_url(body: SubmitUrlIn, request: Request, user: CurrentUser, db: DB):
    """Add a single public job link. It is stored on a per-user 'Submitted links' source and fetched by a worker."""
    url = str(body.url)
    try: net.assert_public_url(url)
    except net.FetchError as e: raise AppError(422, "blocked_url", str(e))
    s = db.scalar(select(JobSource).where(JobSource.user_id == user.id, JobSource.kind == "url"))
    if s is None:
        usage.check_limit(db, user, "sources")
        s = JobSource(user_id=user.id, kind="url", name="Submitted links", location="user-submitted", config={"urls": []}, scan_interval_minutes=1440,
                      status="active", next_scan_at=datetime.now(timezone.utc) + timedelta(days=3650))  # on-demand only
        db.add(s); db.flush()
    urls = list(s.config.get("urls", []))
    if url not in urls: urls.append(url)
    s.config = {"urls": urls[-50:]}
    db.commit()
    run = enqueue_scan(db, s)
    return {"queued": True, "source_id": s.id, "run_id": run.id}
