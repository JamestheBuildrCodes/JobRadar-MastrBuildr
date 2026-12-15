import uuid
from typing import Optional
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from ..deps import CurrentUser, DB, page_params
from ..errors import not_found
from ..models import DismissedJob, Job, JobMatch, Resume
from ..ratelimit import limiter
from ..workers.enqueue import enqueue_recompute
from .jobs import job_dict, states

router = APIRouter(prefix="/matches", tags=["matches"])
LABEL = "Heuristic score (heuristic-v1): explainable keyword, experience, location and salary rules. It is not an AI judgement."

def mdict(m: JobMatch, resume_title=None) -> dict:
    return {"score": m.score, "category": m.category, "confidence": m.confidence, "breakdown": m.breakdown, "matched_skills": m.matched_skills,
            "missing_skills": m.missing_skills, "concerns": m.concerns, "explanation": m.explanation, "method": m.method, "method_note": LABEL,
            "suggested_resume": {"id": m.suggested_resume_id, "title": resume_title} if m.suggested_resume_id else None,
            "next_action": ("Review and start an application" if m.score >= 70 else "Check the gaps before applying") if m.score >= 45 else "Probably skip unless the gaps are fixable",
            "computed_at": m.updated_at}

@router.get("")
def list_(user: CurrentUser, db: DB, min_score: Optional[int] = None, category: Optional[str] = None, sort: str = "score", limit: int = 25, offset: int = 0):
    limit, offset = page_params(limit, offset)
    stmt = (select(JobMatch, Job).join(Job, Job.id == JobMatch.job_id).where(JobMatch.user_id == user.id)
            .where(~JobMatch.job_id.in_(select(DismissedJob.job_id).where(DismissedJob.user_id == user.id))))
    if min_score is not None: stmt = stmt.where(JobMatch.score >= min_score)
    if category: stmt = stmt.where(JobMatch.category == category)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(JobMatch.updated_at.desc() if sort == "recent" else JobMatch.score.desc(), Job.id).limit(limit).offset(offset)).all()
    titles = {r.id: r.title for r in db.scalars(select(Resume).where(Resume.user_id == user.id))}
    st = states(db, user.id, [j.id for _, j in rows])
    return {"total": total, "items": [{"job": job_dict(j, st[j.id]), "match": mdict(m, titles.get(m.suggested_resume_id))} for m, j in rows]}

@router.get("/{job_id}")
def detail(job_id: uuid.UUID, user: CurrentUser, db: DB):
    m = db.scalar(select(JobMatch).where(JobMatch.user_id == user.id, JobMatch.job_id == job_id))
    if m is None: raise not_found("Match")
    r = db.get(Resume, m.suggested_resume_id) if m.suggested_resume_id else None
    return {"job": job_dict(db.get(Job, job_id)), "match": mdict(m, r.title if r else None)}

@router.post("/recompute", status_code=202, dependencies=[Depends(limiter("recompute", 6, 300))])
def recompute(user: CurrentUser):
    """Re-score every job you have discovered (run after changing your profile or CVs). Handled by a worker."""
    enqueue_recompute(user.id)
    return {"queued": True}
