"""Transparent, explainable matching. Every dimension is scored 0..1 or None (unknown). Unknown is NOT a mismatch:
unknown dimensions are dropped and the remaining weights renormalised; `confidence` reports how much of the weight was knowable."""
from dataclasses import dataclass, field
from datetime import date
from typing import Optional
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..constants import match_category
from ..models import CareerProfile, Experience, Job, JobMatch, JobSkill, Resume, ResumeVersion, Skill
from . import usage
from .dedupe import jaccard, title_tokens
from .extract import categorize
from .skills import normalize_skill

WEIGHTS = {"skills": 0.40, "role": 0.12, "experience": 0.14, "seniority": 0.08, "location": 0.12, "salary": 0.06, "employment": 0.08}
LEVELS = {"intern": 0, "junior": 1, "mid": 2, "senior": 3, "lead": 4}
METHOD = "heuristic-v1"

@dataclass
class Snapshot:
    skills: set = field(default_factory=set)
    years: Optional[float] = None
    seniority: str = ""
    location: str = ""
    country: str = ""
    remote_pref: str = "any"
    preferred_locations: list = field(default_factory=list)
    employment_types: list = field(default_factory=list)
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    currency: str = "USD"
    desired_roles: list = field(default_factory=list)
    resumes: list = field(default_factory=list)  # (id, category, is_default, skills)

def load_snapshot(db: Session, user_id) -> Snapshot:
    p = db.scalar(select(CareerProfile).where(CareerProfile.user_id == user_id))
    s = Snapshot()
    if p:
        s.years, s.seniority, s.location, s.country = p.years_experience, p.seniority, p.location, p.country
        s.remote_pref, s.preferred_locations, s.employment_types = p.remote_preference, list(p.preferred_locations or []), list(p.employment_types or [])
        s.salary_min, s.salary_max, s.currency, s.desired_roles = p.salary_min, p.salary_max, p.salary_currency, list(p.desired_roles or [])
    s.skills = {sk.normalized_name for sk in db.scalars(select(Skill).where(Skill.user_id == user_id))}
    if s.years is None:
        days = 0
        for e in db.scalars(select(Experience).where(Experience.user_id == user_id)):
            if e.start_date:
                days += max(0, ((e.end_date or date.today()) - e.start_date).days)
        s.years = round(days / 365, 1) if days else None
    for r in db.scalars(select(Resume).where(Resume.user_id == user_id)):
        v = db.scalar(select(ResumeVersion).where(ResumeVersion.resume_id == r.id, ResumeVersion.version_no == r.current_version_no))
        rs = {normalize_skill(x) for x in (v.parsed or {}).get("skills", [])} if v and v.parse_status in ("parsed", "confirmed") else set()
        s.resumes.append((r.id, r.category, r.is_default, rs))
        s.skills |= set() if not s.skills else set()
    return s

def suggest_resume(s: Snapshot, job_category: str, job_skills: set):
    if not s.resumes: return None
    same = [r for r in s.resumes if r[1] == job_category and job_category != "other"]
    pool = same or [r for r in s.resumes if r[3] & job_skills]
    if pool:
        return max(pool, key=lambda r: (len(r[3] & job_skills), r[2]))[0]
    default = [r for r in s.resumes if r[2]]
    return default[0][0] if default else None

def compute(s: Snapshot, job: Job, job_skills: list[str]) -> dict:
    js = {normalize_skill(x) for x in job_skills}
    all_skills = s.skills | {x for r in s.resumes for x in r[3]}
    matched, missing, concerns, dims = sorted(js & all_skills), sorted(js - all_skills), [], {}

    dims["skills"] = (len(matched) / len(js)) if js and all_skills else (0.0 if js and not all_skills else None)
    if js and not all_skills: concerns.append("Add skills to your profile or upload a CV so skills can be compared.")

    if s.desired_roles:
        jt = title_tokens(job.title)
        best = 0.0
        for role in s.desired_roles:
            rt = title_tokens(role)
            if rt and rt <= jt: best = 1.0
            else:
                best = max(best, jaccard(rt, jt), 0.7 if categorize(role, "") == job.category != "other" else 0.0)
        dims["role"] = best
    else:
        dims["role"] = None

    if job.experience_min_years and s.years is not None:
        dims["experience"] = min(1.0, s.years / job.experience_min_years)
        if s.years < job.experience_min_years:
            concerns.append(f"The job asks for {job.experience_min_years:g}+ years; your profile shows {s.years:g}.")
    else:
        dims["experience"] = None

    if job.seniority and s.seniority:
        gap = abs(LEVELS.get(job.seniority, 2) - LEVELS.get(s.seniority, 2))
        dims["seniority"] = 1.0 if gap == 0 else 0.6 if gap == 1 else 0.2
        if gap >= 2: concerns.append(f"Seniority differs ({job.seniority} role, {s.seniority} profile).")
    else:
        dims["seniority"] = None

    if job.work_mode == "remote":
        dims["location"] = 1.0 if s.remote_pref in ("any", "remote_only") else 0.6
    elif job.work_mode and s.remote_pref == "remote_only":
        dims["location"] = 0.1; concerns.append("You prefer remote work; this role is " + job.work_mode + ".")
    elif job.location or job.country:
        places = [p.lower() for p in s.preferred_locations + [s.location, s.country] if p]
        hay = f"{job.location} {job.country}".lower()
        dims["location"] = 1.0 if any(p in hay or (job.country and job.country.lower() in p) for p in places) else (0.3 if places else None)
        if dims["location"] == 0.3: concerns.append(f"Location ({job.location or job.country}) is outside your preferred locations.")
    else:
        dims["location"] = None

    if job.salary_min and s.salary_min and job.salary_currency == s.currency and job.salary_period in ("year", ""):
        hi = job.salary_max or job.salary_min
        dims["salary"] = 1.0 if hi >= s.salary_min else max(0.0, hi / s.salary_min)
        if hi < s.salary_min: concerns.append("Advertised pay is below your minimum.")
    else:
        dims["salary"] = None
        if job.salary_min and s.salary_min and job.salary_currency != s.currency:
            concerns.append("Salary is in a different currency, so it could not be compared.")

    dims["employment"] = (1.0 if job.employment_type in s.employment_types else 0.3) if job.employment_type and s.employment_types else None

    known = {k: v for k, v in dims.items() if v is not None}
    wsum = sum(WEIGHTS[k] for k in known)
    score = round(100 * sum(WEIGHTS[k] * v for k, v in known.items()) / wsum) if wsum else 0
    unknown = [k for k, v in dims.items() if v is None]
    parts = []
    if js: parts.append(f"{len(matched)} of {len(js)} listed skills match" + (f" ({', '.join(matched[:5])})" if matched else "") + ".")
    if missing: parts.append("Missing: " + ", ".join(missing[:6]) + ".")
    if unknown: parts.append("Not enough information to judge: " + ", ".join(unknown) + " (not counted against the score).")
    if not wsum: parts.append("There is not enough profile or job information to produce a meaningful score yet.")
    return {"score": max(0, min(100, score)), "category": match_category(score), "confidence": round(wsum, 2),
            "breakdown": {k: {"score": None if v is None else round(v, 2), "weight": WEIGHTS[k]} for k, v in dims.items()},
            "matched_skills": matched, "missing_skills": missing, "concerns": concerns, "explanation": " ".join(parts)}

def upsert_match(db: Session, user, job: Job, s: Optional[Snapshot] = None) -> Optional[JobMatch]:
    s = s or load_snapshot(db, user.id)
    skills = [r for r in db.scalars(select(JobSkill.name).where(JobSkill.job_id == job.id))]
    res = compute(s, job, skills)
    rid = suggest_resume(s, job.category, {normalize_skill(x) for x in skills})
    m = db.scalar(select(JobMatch).where(JobMatch.user_id == user.id, JobMatch.job_id == job.id))
    if m is None:
        if not usage.within_limit(db, user, "job_matches"):
            return None
        m = JobMatch(user_id=user.id, job_id=job.id, score=res["score"], category=res["category"])
        db.add(m); usage.increment(db, user.id, "job_matches")
    m.score, m.category, m.confidence, m.breakdown = res["score"], res["category"], res["confidence"], res["breakdown"]
    m.matched_skills, m.missing_skills, m.concerns, m.explanation = res["matched_skills"], res["missing_skills"], res["concerns"], res["explanation"]
    m.suggested_resume_id, m.method = rid, METHOD
    db.flush()
    return m
