from sqlalchemy import select
from jobradar.db.models import Job, SearchProfile, UserJob
from jobradar.db.session import SessionLocal
from jobradar.core.schemas import SearchCriteria, RawJob
from jobradar.core.matching import score

def criteria_from_profile(p: SearchProfile):
    return SearchCriteria(p.role, [x.strip() for x in p.locations.split(",") if x.strip()], p.remote_preference, p.salary_min, p.salary_currency, p.employment_type, p.experience_min, p.experience_max, [x.strip() for x in p.skills.split(",") if x.strip()], [x.strip() for x in p.excluded_keywords.split(",") if x.strip()])

def rank_for_profile(profile_id:int, user_id:int, limit=20):
    s=SessionLocal(); p=s.get(SearchProfile, profile_id)
    if not p: return []
    c=criteria_from_profile(p); jobs=s.scalars(select(Job).where(Job.active==True).order_by(Job.posted_at.desc())).all(); ranked=[]
    for j in jobs:
        r=score(c, RawJob(j.source,j.source_job_id,j.title,j.company,j.company_url,j.canonical_url,j.location,j.remote_type,j.employment_type,j.salary_min,j.salary_max,j.salary_currency,j.experience_min,j.experience_max,j.description,j.skills.split(", ") if j.skills else [],j.posted_at))
        if r.score >= p.min_match_score:
            ranked.append((r.score,j,r))
            existing=s.scalar(select(UserJob).where(UserJob.user_id==user_id,UserJob.job_id==j.id))
            if existing: existing.match_score=r.score; existing.explanation="; ".join(r.reasons)
            else: s.add(UserJob(user_id=user_id,job_id=j.id,match_score=r.score,explanation="; ".join(r.reasons)))
    s.commit(); s.close(); ranked.sort(key=lambda x:(x[0], x[1].quality_score), reverse=True); return ranked[:limit]
