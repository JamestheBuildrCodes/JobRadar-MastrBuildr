import uuid
from datetime import date, datetime
from typing import Optional
from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base, Entity, JSONType, dt, user_fk

class JobMatch(Base, Entity):
    __tablename__ = "job_matches"
    __table_args__ = (UniqueConstraint("user_id", "job_id"), CheckConstraint("score BETWEEN 0 AND 100"))
    user_id: Mapped[uuid.UUID] = user_fk()
    job_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    score: Mapped[int] = mapped_column(Integer, index=True)
    category: Mapped[str] = mapped_column(String(12))
    confidence: Mapped[float] = mapped_column(default=1.0)
    breakdown: Mapped[dict] = mapped_column(JSONType, default=dict)
    matched_skills: Mapped[list] = mapped_column(JSONType, default=list)
    missing_skills: Mapped[list] = mapped_column(JSONType, default=list)
    concerns: Mapped[list] = mapped_column(JSONType, default=list)
    explanation: Mapped[str] = mapped_column(Text, default="")
    suggested_resume_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True)
    method: Mapped[str] = mapped_column(String(30), default="heuristic-v1")

class SavedJob(Base, Entity):
    __tablename__ = "saved_jobs"
    __table_args__ = (UniqueConstraint("user_id", "job_id"),)
    user_id: Mapped[uuid.UUID] = user_fk()
    job_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    interested: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str] = mapped_column(Text, default="")

class DismissedJob(Base, Entity):
    __tablename__ = "dismissed_jobs"
    __table_args__ = (UniqueConstraint("user_id", "job_id"),)
    user_id: Mapped[uuid.UUID] = user_fk()
    job_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    reason: Mapped[str] = mapped_column(String(200), default="")

class Application(Base, Entity):
    __tablename__ = "applications"
    user_id: Mapped[uuid.UUID] = user_fk()
    job_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True, index=True)
    company: Mapped[str] = mapped_column(String(200))
    position: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(20), default="interested", index=True)
    resume_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True)
    cover_letter: Mapped[str] = mapped_column(Text, default="")
    cover_letter_origin: Mapped[str] = mapped_column(String(20), default="")  # "" | draft | user_edited
    application_email: Mapped[str] = mapped_column(Text, default="")
    application_url: Mapped[str] = mapped_column(String(1000), default="")
    submitted_at: Mapped[Optional[datetime]] = dt()
    follow_up_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    interview_details: Mapped[dict] = mapped_column(JSONType, default=dict)
    prepared_by: Mapped[str] = mapped_column(String(20), default="user")  # user | automation

class ApplicationDocument(Base, Entity):
    __tablename__ = "application_documents"
    application_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = user_fk()
    kind: Mapped[str] = mapped_column(String(20))  # cover_letter | email | resume_snapshot | other
    title: Mapped[str] = mapped_column(String(200), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    storage_key: Mapped[str] = mapped_column(String(400), default="")

class ApplicationAnswer(Base, Entity):
    __tablename__ = "application_answers"
    application_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = user_fk()
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(20), default="user")  # user | profile | needs_input
    verified: Mapped[bool] = mapped_column(Boolean, default=False)

class ApplicationEvent(Base, Entity):
    __tablename__ = "application_events"
    application_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = user_fk()
    kind: Mapped[str] = mapped_column(String(30))
    from_status: Mapped[str] = mapped_column(String(20), default="")
    to_status: Mapped[str] = mapped_column(String(20), default="")
    message: Mapped[str] = mapped_column(Text, default="")
    meta: Mapped[dict] = mapped_column(JSONType, default=dict)

class ApprovalRequest(Base, Entity):
    __tablename__ = "approval_requests"
    user_id: Mapped[uuid.UUID] = user_fk()
    application_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(12), default="pending", index=True)  # pending | approved | rejected
    package: Mapped[dict] = mapped_column(JSONType, default=dict)
    destination: Mapped[str] = mapped_column(String(1000), default="")
    decided_at: Mapped[Optional[datetime]] = dt()
    decision_note: Mapped[str] = mapped_column(Text, default="")

class AutomationRule(Base, Entity):
    __tablename__ = "automation_rules"
    user_id: Mapped[uuid.UUID] = user_fk()
    name: Mapped[str] = mapped_column(String(120))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    config: Mapped[dict] = mapped_column(JSONType, default=dict)

class Notification(Base, Entity):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("user_id", "dedupe_key"),)
    user_id: Mapped[uuid.UUID] = user_fk()
    kind: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str] = mapped_column(String(300), default="")
    data: Mapped[dict] = mapped_column(JSONType, default=dict)
    dedupe_key: Mapped[str] = mapped_column(String(120))
    read_at: Mapped[Optional[datetime]] = dt()
    deliver_after: Mapped[Optional[datetime]] = dt()
    delivered: Mapped[dict] = mapped_column(JSONType, default=dict)  # channel -> ISO time

class NotificationPreference(Base, Entity):
    __tablename__ = "notification_preferences"
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    channels: Mapped[dict] = mapped_column(JSONType, default=lambda: {"in_app": True, "email": False, "telegram": False})
    frequency: Mapped[str] = mapped_column(String(10), default="instant")  # instant | daily | weekly
    min_score: Mapped[int] = mapped_column(Integer, default=70)
    categories: Mapped[list] = mapped_column(JSONType, default=list)  # empty = all
    remote_only: Mapped[bool] = mapped_column(Boolean, default=False)
    quiet_start: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # hour 0-23 in user's timezone
    quiet_end: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    telegram_chat_id: Mapped[str] = mapped_column(String(40), default="")
