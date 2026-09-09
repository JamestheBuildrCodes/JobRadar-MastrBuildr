from dataclasses import dataclass, field
from datetime import datetime

@dataclass
class RawJob:
    source: str
    source_job_id: str | None
    title: str
    company: str = "Unknown"
    company_url: str | None = None
    url: str = ""
    location: str = ""
    remote_type: str = "unknown"
    employment_type: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    experience_min: int | None = None
    experience_max: int | None = None
    description: str = ""
    skills: list[str] = field(default_factory=list)
    posted_at: datetime | None = None

@dataclass
class SearchCriteria:
    role: str
    locations: list[str] = field(default_factory=list)
    remote_preference: str = "any"
    salary_min: float | None = None
    salary_currency: str | None = None
    employment_type: str | None = None
    experience_min: int | None = None
    experience_max: int | None = None
    skills: list[str] = field(default_factory=list)
    excluded_keywords: list[str] = field(default_factory=list)

@dataclass
class MatchResult:
    score: int
    reasons: list[str]
    penalties: list[str]
