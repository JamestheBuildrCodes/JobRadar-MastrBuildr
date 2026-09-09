from datetime import datetime, timezone, timedelta
from jobradar.core.schemas import RawJob

def quality(job: RawJob) -> tuple[int, list[str]]:
    score = 100; reasons=[]
    if not job.url.startswith(("http://", "https://")):
        score -= 40; reasons.append("Invalid job URL")
    if not job.company or job.company == "Unknown":
        score -= 10; reasons.append("Company missing")
    if not job.description or len(job.description) < 120:
        score -= 10; reasons.append("Sparse description")
    if job.posted_at:
        age = datetime.now(timezone.utc) - job.posted_at.astimezone(timezone.utc)
        if age > timedelta(days=30): score -= 15; reasons.append("Older than 30 days")
    return max(0, score), reasons
