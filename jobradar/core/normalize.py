import hashlib, re
from datetime import datetime, timezone
from jobradar.core.schemas import RawJob

def clean_text(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "")).strip()

def canonicalize_url(url: str) -> str:
    return url.split("#", 1)[0].rstrip("/")

def fingerprint(job: RawJob) -> str:
    key = "|".join([
        clean_text(job.company).lower(),
        clean_text(job.title).lower(),
        clean_text(job.location).lower(),
    ])
    return hashlib.sha256(key.encode()).hexdigest()

def normalize_job(job: RawJob) -> RawJob:
    job.title = clean_text(job.title)
    job.company = clean_text(job.company) or "Unknown"
    job.location = clean_text(job.location)
    job.description = clean_text(job.description)
    job.url = canonicalize_url(job.url)
    job.skills = sorted({clean_text(s).lower() for s in job.skills if clean_text(s)})
    if job.posted_at and job.posted_at.tzinfo is None:
        job.posted_at = job.posted_at.replace(tzinfo=timezone.utc)
    return job
