import uuid
from datetime import date, datetime
from typing import Optional
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base, Entity, JSONType, dt, user_fk

class JobSource(Base, Entity):
    __tablename__ = "job_sources"
    __table_args__ = (UniqueConstraint("user_id", "kind", "location"),)
    user_id: Mapped[uuid.UUID] = user_fk()
    kind: Mapped[str] = mapped_column(String(20))  # rss | website | ats | telegram | url
    name: Mapped[str] = mapped_column(String(200))
    location: Mapped[str] = mapped_column(String(500))  # feed/page URL, ATS board token or Telegram handle
    config: Mapped[dict] = mapped_column(JSONType, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)  # active | paused | error
    scan_interval_minutes: Mapped[int] = mapped_column(Integer, default=60)
    last_scan_at: Mapped[Optional[datetime]] = dt()
    last_success_at: Mapped[Optional[datetime]] = dt()
    next_scan_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str] = mapped_column(String(500), default="")
    jobs_found: Mapped[int] = mapped_column(Integer, default=0)

class SourceScanRun(Base, Entity):
    __tablename__ = "source_scan_runs"
    source_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("job_sources.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = user_fk()
    status: Mapped[str] = mapped_column(String(20), default="running")  # running | succeeded | failed
    started_at: Mapped[datetime] = dt(False)
    finished_at: Mapped[Optional[datetime]] = dt()
    items_seen: Mapped[int] = mapped_column(Integer, default=0)
    items_new: Mapped[int] = mapped_column(Integer, default=0)
    jobs_created: Mapped[int] = mapped_column(Integer, default=0)
    jobs_linked: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(String(500), default="")
    task_id: Mapped[str] = mapped_column(String(64), default="")

class Job(Base, Entity):
    """Global job record shared by all tenants. Per-user state lives in matches/saved/dismissed/applications."""
    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_company_norm", "company_norm"),)
    title: Mapped[str] = mapped_column(String(300))
    company: Mapped[str] = mapped_column(String(200), default="")
    company_norm: Mapped[str] = mapped_column(String(200), default="")
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    canonical_url: Mapped[Optional[str]] = mapped_column(String(1000), unique=True, nullable=True)
    application_url: Mapped[str] = mapped_column(String(1000), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    responsibilities: Mapped[list] = mapped_column(JSONType, default=list)
    requirements: Mapped[list] = mapped_column(JSONType, default=list)
    experience_min_years: Mapped[Optional[float]] = mapped_column(nullable=True)
    seniority: Mapped[str] = mapped_column(String(20), default="")
    location: Mapped[str] = mapped_column(String(300), default="")
    country: Mapped[str] = mapped_column(String(80), default="")
    work_mode: Mapped[str] = mapped_column(String(10), default="")  # remote | hybrid | onsite | "" (unknown)
    employment_type: Mapped[str] = mapped_column(String(20), default="")
    salary_min: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    salary_max: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    salary_currency: Mapped[str] = mapped_column(String(3), default="")
    salary_period: Mapped[str] = mapped_column(String(10), default="")  # year | month | hour
    category: Mapped[str] = mapped_column(String(40), default="other", index=True)
    deadline: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    published_at: Mapped[Optional[datetime]] = dt()
    first_seen_at: Mapped[datetime] = dt(False)
    extraction_method: Mapped[str] = mapped_column(String(30), default="heuristic")

class JobSkill(Base, Entity):
    __tablename__ = "job_skills"
    __table_args__ = (UniqueConstraint("job_id", "normalized_name"),)
    job_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    normalized_name: Mapped[str] = mapped_column(String(100), index=True)

class SourceItem(Base, Entity):
    """Raw collected item plus provenance. One row per (source, external id)."""
    __tablename__ = "source_items"
    __table_args__ = (UniqueConstraint("source_id", "external_id"),)
    source_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("job_sources.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = user_fk()
    external_id: Mapped[str] = mapped_column(String(500))
    url: Mapped[str] = mapped_column(String(1000), default="")
    title: Mapped[str] = mapped_column(String(500), default="")
    raw_text: Mapped[str] = mapped_column(Text, default="")
    content_hash: Mapped[str] = mapped_column(String(64))
    published_at: Mapped[Optional[datetime]] = dt()
    status: Mapped[str] = mapped_column(String(20), default="new", index=True)  # new | job | not_job | duplicate | invalid | failed
    job_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True, index=True)
    error: Mapped[str] = mapped_column(String(300), default="")
