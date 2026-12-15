import hashlib
import re
from difflib import SequenceMatcher
from typing import Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..models import Job
from .textutil import tokens

TRACKING = {"fbclid", "gclid", "ref", "ref_src", "source", "src", "mc_cid", "mc_eid", "igshid", "trk"}
SUFFIXES = {"inc", "llc", "ltd", "limited", "gmbh", "corp", "corporation", "co", "plc", "sa", "ag", "bv", "pty"}
TITLE_NOISE = {"remote", "hiring", "urgent", "hybrid", "onsite", "full", "time", "part", "job", "needed", "wanted"}

def normalize_url(url: str) -> str:
    if not url:
        return ""
    p = urlsplit(url.strip())
    host = (p.hostname or "").lower().removeprefix("www.")
    q = sorted((k, v) for k, v in parse_qsl(p.query) if not k.lower().startswith("utm_") and k.lower() not in TRACKING)
    path = p.path.rstrip("/") or ""
    return urlunsplit((p.scheme.lower() or "https", host + (f":{p.port}" if p.port and p.port not in (80, 443) else ""), path, urlencode(q), ""))

def norm_company(name: str) -> str:
    words = [w for w in re.sub(r"[^a-z0-9 ]", " ", name.lower()).split() if w not in SUFFIXES]
    return " ".join(words)

ABBREV = {"sr": "senior", "jr": "junior", "dev": "developer", "eng": "engineer", "mgr": "manager", "swe": "software engineer", "va": "virtual assistant", "csr": "customer support representative"}

def title_tokens(title: str) -> set[str]:
    t = re.sub(r"\(.*?\)", " ", title.lower())
    words = " ".join(ABBREV.get(w, w) for w in re.findall(r"[a-z0-9+#]+", t))
    return {w for w in words.split() if w not in TITLE_NOISE}

def fingerprint(company: str, title: str, location: str, work_mode: str) -> str:
    loc = "remote" if work_mode == "remote" else re.sub(r"[^a-z0-9]", "", location.lower())
    key = f"{norm_company(company)}|{' '.join(sorted(title_tokens(title)))}|{loc}"
    return hashlib.sha256(key.encode()).hexdigest()

def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0

def find_duplicate(db: Session, cand) -> Optional[Job]:
    """1) same normalised URL  2) same fingerprint  3) same company with near-identical title and compatible location."""
    urls = {u for u in (normalize_url(cand.source_url), normalize_url(cand.application_url)) if u}
    if urls:
        job = db.scalar(select(Job).where(Job.canonical_url.in_(urls)))
        if job: return job
    fp = fingerprint(cand.company, cand.title, cand.location, cand.work_mode)
    job = db.scalar(select(Job).where(Job.fingerprint == fp))
    if job: return job
    cn = norm_company(cand.company)
    ct = title_tokens(cand.title)
    if cn:
        for other in db.scalars(select(Job).where(Job.company_norm == cn).limit(200)):
            if jaccard(ct, title_tokens(other.title)) >= 0.85 and _locations_compatible(cand, other):
                return other
    else:
        for other in db.scalars(select(Job).where(Job.title == cand.title).limit(50)):
            if SequenceMatcher(None, cand.description[:400], other.description[:400]).ratio() >= 0.92:
                return other
    return None

def _locations_compatible(cand, job: Job) -> bool:
    a, b = re.sub(r"[^a-z]", "", cand.location.lower()), re.sub(r"[^a-z]", "", job.location.lower())
    if not a or not b or a in b or b in a: return True
    return cand.work_mode == "remote" and job.work_mode == "remote"

def merge_into(job: Job, cand) -> None:
    """A duplicate sighting may know more than the first one: fill gaps, never overwrite known values."""
    for attr in ("company", "location", "country", "work_mode", "employment_type", "seniority", "salary_currency", "salary_period", "application_url"):
        if not getattr(job, attr) and getattr(cand, attr):
            setattr(job, attr, getattr(cand, attr))
    for attr in ("salary_min", "salary_max", "experience_min_years", "deadline", "published_at"):
        if getattr(job, attr) is None and getattr(cand, attr) is not None:
            setattr(job, attr, getattr(cand, attr))
    if len(cand.description) > len(job.description):
        job.description = cand.description
    if not job.requirements and cand.requirements: job.requirements = cand.requirements
    if not job.responsibilities and cand.responsibilities: job.responsibilities = cand.responsibilities
    job.company_norm = norm_company(job.company)
