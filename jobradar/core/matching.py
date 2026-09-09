import re
from jobradar.core.schemas import SearchCriteria, MatchResult, RawJob

ROLE_WEIGHT = 30
SKILL_WEIGHT = 30
LOCATION_WEIGHT = 15
REMOTE_WEIGHT = 10
EXPERIENCE_WEIGHT = 10
SALARY_WEIGHT = 5

def tokens(text: str) -> set[str]:
    return {x for x in re.findall(r"[a-zA-Z0-9+#.-]+", text.lower()) if len(x) > 1}

def _role_score(criteria: SearchCriteria, job: RawJob) -> tuple[int, str | None]:
    q, t = tokens(criteria.role), tokens(job.title + " " + job.description[:2000])
    if not q: return 0, None
    overlap = len(q & t) / len(q)
    pts = round(ROLE_WEIGHT * min(overlap, 1))
    return pts, f"Role overlap {round(overlap*100)}%" if pts else None

def _skill_score(criteria: SearchCriteria, job: RawJob) -> tuple[int, list[str]]:
    required = {s.lower() for s in criteria.skills}
    if not required: return SKILL_WEIGHT, []
    hay = tokens(" ".join(job.skills) + " " + job.description)
    matched = [s for s in required if s in hay or tokens(s) <= hay]
    return round(SKILL_WEIGHT * len(matched) / len(required)), [f"Skill: {s}" for s in matched]

def _location_score(criteria: SearchCriteria, job: RawJob) -> tuple[int, str | None]:
    if not criteria.locations: return LOCATION_WEIGHT, None
    loc = job.location.lower()
    for wanted in criteria.locations:
        if wanted.lower() in loc: return LOCATION_WEIGHT, f"Location: {wanted}"
    if job.remote_type in {"remote", "hybrid"} and criteria.remote_preference in {"remote", "any"}:
        return LOCATION_WEIGHT, "Remote-compatible location"
    return 0, None

def score(criteria: SearchCriteria, job: RawJob) -> MatchResult:
    total = 0; reasons=[]; penalties=[]
    p, r = _role_score(criteria, job); total += p; r and reasons.append(r)
    p, rs = _skill_score(criteria, job); total += p; reasons.extend(rs)
    p, r = _location_score(criteria, job); total += p; r and reasons.append(r)
    if criteria.remote_preference == "remote":
        if job.remote_type == "remote": total += REMOTE_WEIGHT; reasons.append("Remote preference matched")
        elif job.remote_type == "onsite": penalties.append("On-site role"); total -= 15
        else: total += 5
    else: total += REMOTE_WEIGHT
    if criteria.experience_min is not None and job.experience_max is not None:
        if job.experience_max >= criteria.experience_min:
            total += EXPERIENCE_WEIGHT; reasons.append("Experience range compatible")
        else:
            penalties.append("Experience mismatch"); total -= 8
    else:
        total += EXPERIENCE_WEIGHT
    if criteria.salary_min is not None and job.salary_max is not None:
        if criteria.salary_currency and job.salary_currency and criteria.salary_currency.upper() == job.salary_currency.upper() and job.salary_max >= criteria.salary_min:
            total += SALARY_WEIGHT; reasons.append("Salary meets floor")
        elif job.salary_currency is None:
            total += 2
            reasons.append("Salary not disclosed")
        else:
            penalties.append("Salary below/unknown currency")
    else:
        total += SALARY_WEIGHT
    hay = (job.title + " " + job.description).lower()
    for bad in criteria.excluded_keywords:
        if bad.lower() in hay:
            total -= 20; penalties.append(f"Excluded keyword: {bad}")
    total = max(0, min(100, round(total)))
    return MatchResult(total, reasons[:6], penalties[:4])
