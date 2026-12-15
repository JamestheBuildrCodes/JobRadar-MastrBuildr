import logging
from sqlalchemy.orm import Session
from ..models import User
from . import automation, matching, notifications

log = logging.getLogger("app.pipeline")

def after_job_linked(db: Session, user_id, job) -> None:
    """Match a newly linked job for one user, then notify and (if a rule allows) prepare an application for approval."""
    user = db.get(User, user_id)
    if user is None or not automation.flag(db, user_id, "auto_match"): return
    try:
        with db.begin_nested():
            m = matching.upsert_match(db, user, job)
            if m is None: return
            if automation.flag(db, user_id, "auto_notify"): notifications.notify_match(db, user, job, m)
            automation.apply_rules(db, user, job, m)
    except Exception:
        log.exception("post-processing failed for job %s", job.id)
