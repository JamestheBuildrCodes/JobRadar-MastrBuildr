from datetime import date, datetime, timedelta, timezone
from fastapi import APIRouter
from sqlalchemy import Date, cast, func, select
from ..constants import RESPONDED, SUBMITTED_OR_LATER
from ..deps import CurrentUser, DB
from ..models import (Application, ApplicationEvent, Job, JobMatch, JobSkill, JobSource, SavedJob, Skill, SourceItem, SourceScanRun)

router = APIRouter(prefix="/analytics", tags=["analytics"])
IN_PROGRESS = ("interested", "preparing", "awaiting_approval", "ready_to_submit")

def rate(num: int, den: int) -> dict:
    """Unavailable is not zero: with no denominator the value is null and available=false."""
    return {"available": den > 0, "value": round(num / den, 3) if den else None, "numerator": num, "denominator": den}

def _user_jobs(user_id):
    return select(SourceItem.job_id).where(SourceItem.user_id == user_id, SourceItem.job_id.is_not(None))

@router.get("/overview")
def overview(user: CurrentUser, db: DB, days: int = 30):
    days = max(1, min(days, 365))
    uid, now = user.id, datetime.now(timezone.utc)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    jobs_sub = _user_jobs(uid)
    total_jobs = db.scalar(select(func.count(func.distinct(SourceItem.job_id))).where(SourceItem.user_id == uid, SourceItem.job_id.is_not(None))) or 0
    new_today = db.scalar(select(func.count(func.distinct(SourceItem.job_id))).where(SourceItem.user_id == uid, SourceItem.job_id.is_not(None), SourceItem.created_at >= today)) or 0
    cnt = lambda *w: db.scalar(select(func.count()).select_from(JobMatch).where(JobMatch.user_id == uid, *w)) or 0
    by_status = dict(db.execute(select(Application.status, func.count()).where(Application.user_id == uid).group_by(Application.status)).all())
    submitted = sum(n for s, n in by_status.items() if s in SUBMITTED_OR_LATER)
    responded = sum(n for s, n in by_status.items() if s in RESPONDED)
    interviewed = db.scalar(select(func.count(func.distinct(Application.id))).outerjoin(ApplicationEvent, ApplicationEvent.application_id == Application.id)
                            .where(Application.user_id == uid, (Application.status.in_(["interview", "offer"])) | (ApplicationEvent.to_status == "interview"))) or 0
    offers = by_status.get("offer", 0)
    horizon = date.today() + timedelta(days=14)
    deadlines = [{"type": "job_deadline", "job_id": j.id, "title": j.title, "company": j.company, "date": j.deadline} for j in
                 db.scalars(select(Job).where(Job.id.in_(jobs_sub), Job.deadline >= date.today(), Job.deadline <= horizon).order_by(Job.deadline).limit(20))]
    deadlines += [{"type": "follow_up", "application_id": a.id, "title": a.position, "company": a.company, "date": a.follow_up_on} for a in
                  db.scalars(select(Application).where(Application.user_id == uid, Application.follow_up_on >= date.today(), Application.follow_up_on <= horizon,
                                                       Application.status.notin_(["archived", "rejected", "withdrawn"])).order_by(Application.follow_up_on).limit(20))]
    series = db.execute(select(cast(SourceItem.created_at, Date).label("d"), func.count(func.distinct(SourceItem.job_id))).where(
        SourceItem.user_id == uid, SourceItem.job_id.is_not(None), SourceItem.created_at >= today - timedelta(days=days - 1)).group_by("d").order_by("d")).all()
    per_day = {d: n for d, n in series}
    over_time = [{"date": (today - timedelta(days=days - 1 - i)).date(), "jobs": per_day.get((today - timedelta(days=days - 1 - i)).date(), 0)} for i in range(days)]
    by_source = []
    for s in db.scalars(select(JobSource).where(JobSource.user_id == uid)):
        ids = select(SourceItem.job_id).where(SourceItem.source_id == s.id, SourceItem.job_id.is_not(None))
        by_source.append({"source_id": s.id, "name": s.name, "kind": s.kind, "jobs": s.jobs_found,
                          "relevant": db.scalar(select(func.count()).select_from(JobMatch).where(JobMatch.user_id == uid, JobMatch.job_id.in_(ids), JobMatch.score >= 70)) or 0})
    mine = {s.normalized_name for s in db.scalars(select(Skill).where(Skill.user_id == uid))}
    top_skills = [{"skill": n, "jobs": c, "you_have_it": n in mine} for n, c in db.execute(
        select(JobSkill.normalized_name, func.count()).where(JobSkill.job_id.in_(jobs_sub)).group_by(JobSkill.normalized_name).order_by(func.count().desc()).limit(15)).all()]
    recent = [{"kind": "application", "message": e.message, "status": e.to_status, "at": e.created_at} for e in
              db.scalars(select(ApplicationEvent).where(ApplicationEvent.user_id == uid).order_by(ApplicationEvent.created_at.desc()).limit(10))]
    return {
        "period_days": days, "generated_at": now,
        "kpis": {"jobs_discovered": total_jobs, "new_today": new_today, "relevant_matches": cnt(JobMatch.score >= 70), "high_priority": cnt(JobMatch.score >= 85),
                 "saved": db.scalar(select(func.count()).select_from(SavedJob).where(SavedJob.user_id == uid)) or 0,
                 "applications_in_progress": sum(n for s, n in by_status.items() if s in IN_PROGRESS), "applications_submitted": submitted,
                 "interviews": interviewed, "offers": offers},
        "rates": {"response_rate": rate(responded, submitted), "interview_rate": rate(interviewed, submitted), "offer_rate": rate(offers, submitted)},
        "jobs_over_time": over_time, "jobs_by_source": by_source,
        "jobs_by_category": [{"category": c, "jobs": n} for c, n in db.execute(select(Job.category, func.count()).where(Job.id.in_(jobs_sub)).group_by(Job.category).order_by(func.count().desc())).all()],
        "match_distribution": {c: n for c, n in db.execute(select(JobMatch.category, func.count()).where(JobMatch.user_id == uid).group_by(JobMatch.category)).all()},
        "applications_by_status": by_status, "top_skills": top_skills, "upcoming": deadlines, "recent_activity": recent,
        "source_health": [{"source_id": s.id, "name": s.name, "status": s.status, "last_success_at": s.last_success_at, "next_scan_at": s.next_scan_at, "last_error": s.last_error}
                          for s in db.scalars(select(JobSource).where(JobSource.user_id == uid))],
    }
