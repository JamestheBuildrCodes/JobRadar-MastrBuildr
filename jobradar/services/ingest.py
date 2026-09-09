from datetime import datetime, timezone
from sqlalchemy import select
from jobradar.db.models import Job, SourceRun
from jobradar.db.session import SessionLocal
from jobradar.core.normalize import normalize_job, fingerprint
from jobradar.core.quality import quality
from jobradar.sources.remoteok import RemoteOKAdapter
from jobradar.sources.wwr import WWRAdapter
from jobradar.sources.arbeitnow import ArbeitnowAdapter

DEFAULT_SOURCES=[RemoteOKAdapter(), WWRAdapter(), ArbeitnowAdapter()]

async def ingest_all(sources=None):
    results=[]
    for source in (sources or DEFAULT_SOURCES):
        started=datetime.now(timezone.utc)
        session=SessionLocal(); run=SourceRun(source=source.name,status="running",started_at=started); session.add(run); session.commit()
        try:
            raw=await source.fetch(); inserted=0
            for item in raw:
                item=normalize_job(item); fp=fingerprint(item); q, qr=quality(item)
                existing=session.scalar(select(Job).where(Job.canonical_url==item.url))
                if existing:
                    existing.quality_score=q; existing.quality_reasons="; ".join(qr); continue
                duplicate=session.scalar(select(Job).where(Job.fingerprint==fp))
                if duplicate: continue
                session.add(Job(source=item.source, source_job_id=item.source_job_id, canonical_url=item.url, fingerprint=fp, title=item.title, company=item.company, company_url=item.company_url, location=item.location, remote_type=item.remote_type, employment_type=item.employment_type, salary_min=item.salary_min, salary_max=item.salary_max, salary_currency=item.salary_currency, experience_min=item.experience_min, experience_max=item.experience_max, description=item.description, skills=", ".join(item.skills), posted_at=item.posted_at, quality_score=q, quality_reasons="; ".join(qr))); inserted+=1
            run.status="success"; run.fetched=len(raw); run.inserted=inserted; run.finished_at=datetime.now(timezone.utc); session.commit(); results.append((source.name,len(raw),inserted,None))
        except Exception as e:
            session.rollback(); run.status="failed"; run.error=str(e)[:2000]; run.finished_at=datetime.now(timezone.utc); session.commit(); results.append((source.name,0,0,str(e)))
        finally: session.close()
    return results
