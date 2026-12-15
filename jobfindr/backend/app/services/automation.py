import logging
from typing import Optional
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..models import Application, AutomationRule
from . import applications as apps, notifications, usage

log = logging.getLogger("app.automation")

# Direct submission is intentionally unavailable: no integration has been built that can verify a submission.
SUPPORTED_SUBMISSION_INTEGRATIONS: list[str] = []

class AutomationConfig(BaseModel):
    auto_scan: bool = True
    auto_extract: bool = True
    auto_match: bool = True
    auto_notify: bool = True
    auto_prepare: bool = False
    min_score_prepare: int = Field(80, ge=0, le=100)
    keywords: list[str] = Field(default_factory=list, max_length=50)
    excluded_keywords: list[str] = Field(default_factory=list, max_length=50)
    remote_only: bool = False
    categories: list[str] = Field(default_factory=list, max_length=20)
    submission_enabled: bool = False

    @field_validator("submission_enabled")
    @classmethod
    def _no_submission(cls, v):
        if v and not SUPPORTED_SUBMISSION_INTEGRATIONS:
            raise ValueError("No supported submission integration is available. Applications always require your approval and manual submission.")
        return v

def configs(db: Session, user_id) -> list[dict]:
    return [r.config or {} for r in db.scalars(select(AutomationRule).where(AutomationRule.user_id == user_id, AutomationRule.enabled.is_(True)))]

def flag(db: Session, user_id, key: str, default: bool = True) -> bool:
    cfgs = configs(db, user_id)
    return default if not cfgs else any(c.get(key, default) for c in cfgs)

def passes(cfg: dict, job) -> bool:
    blob = f"{job.title} {job.description}".lower()
    if any(k.lower() in blob for k in cfg.get("excluded_keywords", []) if k.strip()): return False
    kws = [k for k in cfg.get("keywords", []) if k.strip()]
    if kws and not any(k.lower() in blob for k in kws): return False
    if cfg.get("remote_only") and job.work_mode != "remote": return False
    if cfg.get("categories") and job.category not in cfg["categories"]: return False
    return True

def apply_rules(db: Session, user, job, match) -> Optional[Application]:
    """Prepare an application package for review when a rule says so. Never submits: the result always waits in the approval queue."""
    for cfg in configs(db, user.id):
        if not (cfg.get("auto_prepare") and match.score >= cfg.get("min_score_prepare", 80) and passes(cfg, job)): continue
        if db.scalar(select(Application.id).where(Application.user_id == user.id, Application.job_id == job.id)): return None
        if not usage.within_limit(db, user, "applications_prepared"): return None
        app = apps.create_application(db, user, job=job, status="preparing", prepared_by="automation")
        apps.prepare(db, user, app)
        apps.submit_for_approval(db, user, app)
        notifications.notify(db, user.id, "approval_needed", f"Review application: {job.title}", f"{job.company} · {match.score}% match. Nothing has been submitted.",
                             "/approvals", f"approval:{app.id}")
        return app
    return None
