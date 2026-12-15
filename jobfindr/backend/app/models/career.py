import uuid
from datetime import date, datetime
from typing import Optional
from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base, Entity, JSONType, dt, user_fk

class CareerProfile(Base, Entity):
    __tablename__ = "career_profiles"
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    headline: Mapped[str] = mapped_column(String(200), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    location: Mapped[str] = mapped_column(String(200), default="")
    country: Mapped[str] = mapped_column(String(80), default="")
    years_experience: Mapped[Optional[float]] = mapped_column(nullable=True)
    seniority: Mapped[str] = mapped_column(String(20), default="")  # junior | mid | senior | lead
    desired_roles: Mapped[list] = mapped_column(JSONType, default=list)
    preferred_locations: Mapped[list] = mapped_column(JSONType, default=list)
    remote_preference: Mapped[str] = mapped_column(String(20), default="any")  # any | remote_only | hybrid | onsite
    employment_types: Mapped[list] = mapped_column(JSONType, default=list)
    salary_min: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    salary_max: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    salary_currency: Mapped[str] = mapped_column(String(3), default="USD")
    interests: Mapped[list] = mapped_column(JSONType, default=list)
    onboarding: Mapped[dict] = mapped_column(JSONType, default=dict)

class Experience(Base, Entity):
    __tablename__ = "experiences"
    user_id: Mapped[uuid.UUID] = user_fk()
    company: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(String(200))
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False)
    description: Mapped[str] = mapped_column(Text, default="")
    achievements: Mapped[list] = mapped_column(JSONType, default=list)

class Education(Base, Entity):
    __tablename__ = "education"
    user_id: Mapped[uuid.UUID] = user_fk()
    institution: Mapped[str] = mapped_column(String(200))
    qualification: Mapped[str] = mapped_column(String(200))
    field: Mapped[str] = mapped_column(String(200), default="")
    start_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    end_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

class Skill(Base, Entity):
    __tablename__ = "skills"
    __table_args__ = (UniqueConstraint("user_id", "normalized_name"), CheckConstraint("level IS NULL OR (level BETWEEN 1 AND 5)"))
    user_id: Mapped[uuid.UUID] = user_fk()
    name: Mapped[str] = mapped_column(String(100))
    normalized_name: Mapped[str] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(30), default="technical")
    level: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    years: Mapped[Optional[float]] = mapped_column(nullable=True)

class Certification(Base, Entity):
    __tablename__ = "certifications"
    user_id: Mapped[uuid.UUID] = user_fk()
    name: Mapped[str] = mapped_column(String(200))
    issuer: Mapped[str] = mapped_column(String(200), default="")
    issued_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    expires_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    url: Mapped[str] = mapped_column(String(500), default="")

class Project(Base, Entity):
    __tablename__ = "projects"
    user_id: Mapped[uuid.UUID] = user_fk()
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(String(500), default="")
    skills: Mapped[list] = mapped_column(JSONType, default=list)

class ProfessionalLink(Base, Entity):
    __tablename__ = "professional_links"
    user_id: Mapped[uuid.UUID] = user_fk()
    kind: Mapped[str] = mapped_column(String(20), default="other")  # linkedin | github | website | portfolio | other
    url: Mapped[str] = mapped_column(String(500))
    label: Mapped[str] = mapped_column(String(100), default="")

class Resume(Base, Entity):
    __tablename__ = "resumes"
    user_id: Mapped[uuid.UUID] = user_fk()
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(40), default="other")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    current_version_no: Mapped[int] = mapped_column(Integer, default=0)

class ResumeVersion(Base, Entity):
    __tablename__ = "resume_versions"
    __table_args__ = (UniqueConstraint("resume_id", "version_no"),)
    resume_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("resumes.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = user_fk()
    version_no: Mapped[int] = mapped_column(Integer)
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(400))
    extracted_text: Mapped[str] = mapped_column(Text, default="")
    parsed: Mapped[dict] = mapped_column(JSONType, default=dict)
    parse_status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | parsed | failed | confirmed
    parse_error: Mapped[str] = mapped_column(String(300), default="")
    confirmed_at: Mapped[Optional[datetime]] = dt()
