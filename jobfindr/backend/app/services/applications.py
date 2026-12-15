from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Optional
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..ai.tasks import draft_cover_letter
from ..constants import APPLICATION_STATUSES
from ..errors import AppError
from ..models import (Application, ApplicationAnswer, ApplicationEvent, ApprovalRequest, CareerProfile, Experience, Job, JobMatch,
                      JobSkill, ProfessionalLink, Resume, Skill)
from . import usage

QUESTIONS = ["How many years of experience do you have?", "What are your salary expectations?", "Where are you located?",
             "Please share your LinkedIn or portfolio link.", "Why do you want to work here?", "Are you authorised to work in this country?", "When can you start?"]

def now_utc(): return datetime.now(timezone.utc)

def add_event(db: Session, app: Application, kind: str, message: str = "", from_status: str = "", to_status: str = "", **meta) -> None:
    db.add(ApplicationEvent(application_id=app.id, user_id=app.user_id, kind=kind, message=message, from_status=from_status, to_status=to_status, meta=meta))

def create_application(db: Session, user, *, job: Optional[Job] = None, company: str = "", position: str = "", status: str = "interested",
                       prepared_by: str = "user", **fields) -> Application:
    app = Application(user_id=user.id, job_id=job.id if job else None, company=company or (job.company if job else ""),
                      position=position or (job.title if job else ""), status=status, prepared_by=prepared_by,
                      application_url=fields.pop("application_url", None) or (job.application_url if job else ""), **fields)
    db.add(app); db.flush()
    add_event(db, app, "created", f"Application created ({prepared_by})", to_status=status)
    return app

def pending_request(db: Session, app: Application) -> Optional[ApprovalRequest]:
    return db.scalar(select(ApprovalRequest).where(ApprovalRequest.application_id == app.id, ApprovalRequest.user_id == app.user_id, ApprovalRequest.status == "pending"))

def set_status(db: Session, app: Application, new: str, note: str = "") -> None:
    if new not in APPLICATION_STATUSES:
        raise AppError(422, "invalid_status", "Unknown application status.")
    if new == app.status:
        return
    if new == "submitted":
        raise AppError(409, "confirmation_required", "Use the confirm-submitted action once you have actually submitted this application.")
    if new == "awaiting_approval":
        raise AppError(409, "use_approval_flow", "Use submit-for-approval to place an application in the approval queue.")
    if new == "ready_to_submit" and app.prepared_by == "automation":
        approved = db.scalar(select(ApprovalRequest.id).where(ApprovalRequest.application_id == app.id, ApprovalRequest.status == "approved"))
        if not approved:
            raise AppError(409, "approval_required", "Automation-prepared applications need your approval first.")
    req = pending_request(db, app)
    if req and new != "awaiting_approval":
        req.status, req.decision_note, req.decided_at = "rejected", "Superseded by a manual status change.", now_utc()
    old, app.status = app.status, new
    add_event(db, app, "status_change", note, old, new)

def profile_facts(db: Session, user, prefer_skills: Optional[set] = None) -> dict:
    p = db.scalar(select(CareerProfile).where(CareerProfile.user_id == user.id))
    skills = [s.name for s in db.scalars(select(Skill).where(Skill.user_id == user.id))]
    if prefer_skills:
        skills.sort(key=lambda s: (s.lower() not in prefer_skills, s.lower()))
    recent = db.scalar(select(Experience).where(Experience.user_id == user.id).order_by(Experience.is_current.desc(), Experience.start_date.desc().nullslast()).limit(1))
    links = {l.kind: l.url for l in db.scalars(select(ProfessionalLink).where(ProfessionalLink.user_id == user.id))}
    return {"name": user.full_name, "headline": p.headline if p else "", "years": p.years_experience if p else None,
            "recent": f"{recent.title} at {recent.company}" if recent else "", "skills": skills[:8], "location": p.location if p else "",
            "salary": (p.salary_min, p.salary_max, p.salary_currency) if p and p.salary_min else None, "links": links}

def suggest_answer(q: str, f: dict) -> tuple[str, str]:
    ql = q.lower()
    if "years of experience" in ql and f["years"] is not None: return f"{f['years']:g} years", "profile"
    if "salary" in ql and f["salary"]: return f"{f['salary'][0]}-{f['salary'][1]} {f['salary'][2]} per year", "profile"
    if "located" in ql and f["location"]: return f["location"], "profile"
    if ("linkedin" in ql or "portfolio" in ql) and f["links"]: return next(iter(f["links"].values())), "profile"
    return "", "needs_input"  # never guess: authorisation, start date and motivation must come from the user

def missing_info(db: Session, user, app: Application) -> list[str]:
    f, out = profile_facts(db, user), []
    if not app.resume_id: out.append("No CV selected")
    if not f["headline"]: out.append("Profile headline")
    if f["years"] is None: out.append("Years of experience")
    if not f["links"]: out.append("LinkedIn or portfolio link")
    if not app.application_url: out.append("Application URL")
    return out

def prepare(db: Session, user, app: Application) -> dict:
    usage.check_limit(db, user, "applications_prepared")
    job = db.get(Job, app.job_id) if app.job_id else None
    skills = {x.lower() for x in db.scalars(select(JobSkill.name).where(JobSkill.job_id == job.id))} if job else set()
    facts = profile_facts(db, user, skills)
    warnings: list[str] = []
    if not app.resume_id and job:
        m = db.scalar(select(JobMatch).where(JobMatch.user_id == user.id, JobMatch.job_id == job.id))
        app.resume_id = m.suggested_resume_id if m else None
    if not app.resume_id:
        d = db.scalar(select(Resume).where(Resume.user_id == user.id, Resume.is_default.is_(True)))
        app.resume_id = d.id if d else None
    ctx = SimpleNamespace(title=app.position, position=app.position, company=app.company, description=job.description if job else "")
    letter, origin, warnings = draft_cover_letter(db, user, facts, ctx)
    if app.cover_letter_origin != "user_edited":  # never overwrite the user's own edits
        app.cover_letter, app.cover_letter_origin = letter, "draft"
    app.application_email = (f"Subject: Application for {app.position}\n\nDear Hiring Team,\n\nPlease find my application for the {app.position} role attached. "
                             f"My cover letter and CV are included for your review.\n\nKind regards,\n{facts['name']}")
    for a in db.scalars(select(ApplicationAnswer).where(ApplicationAnswer.application_id == app.id, ApplicationAnswer.source != "user")):
        db.delete(a)
    existing = {a.question for a in db.scalars(select(ApplicationAnswer).where(ApplicationAnswer.application_id == app.id))}
    for q in QUESTIONS:
        if q not in existing:
            ans, src = suggest_answer(q, facts)
            db.add(ApplicationAnswer(application_id=app.id, user_id=user.id, question=q, answer=ans, source=src, verified=False))
    if app.status == "interested": app.status = "preparing"
    usage.increment(db, user.id, "applications_prepared")
    add_event(db, app, "prepared", f"Draft materials prepared ({origin}). Review before approving.", meta_origin=origin)
    db.flush()
    return {"origin": origin, "warnings": warnings, "missing_info": missing_info(db, user, app)}

def build_package(db: Session, app: Application) -> dict:
    job = db.get(Job, app.job_id) if app.job_id else None
    m = db.scalar(select(JobMatch).where(JobMatch.user_id == app.user_id, JobMatch.job_id == app.job_id)) if app.job_id else None
    r = db.get(Resume, app.resume_id) if app.resume_id else None
    answers = [{"question": a.question, "answer": a.answer, "source": a.source} for a in db.scalars(select(ApplicationAnswer).where(ApplicationAnswer.application_id == app.id))]
    return {"position": app.position, "company": app.company, "job_id": str(job.id) if job else None,
            "match": {"score": m.score, "category": m.category, "explanation": m.explanation, "concerns": m.concerns, "matched_skills": m.matched_skills, "missing_skills": m.missing_skills} if m else None,
            "resume": {"id": str(r.id), "title": r.title, "category": r.category} if r else None, "cover_letter": app.cover_letter,
            "application_email": app.application_email, "answers": answers, "destination": app.application_url}

def submit_for_approval(db: Session, user, app: Application) -> ApprovalRequest:
    req = pending_request(db, app)
    if req is None:
        if not (app.cover_letter or app.resume_id):
            raise AppError(422, "nothing_to_approve", "Prepare materials (CV and cover letter) before asking for approval.")
        req = ApprovalRequest(user_id=user.id, application_id=app.id, destination=app.application_url)
        db.add(req)
    req.package = build_package(db, app)
    old, app.status = app.status, "awaiting_approval"
    add_event(db, app, "approval_requested", "Package placed in the approval queue.", old, "awaiting_approval")
    db.flush()
    return req

def decide(db: Session, app: Application, req: ApprovalRequest, approve: bool, note: str = "") -> None:
    if req.status != "pending":
        raise AppError(409, "already_decided", "This request has already been decided.")
    req.status, req.decision_note, req.decided_at = ("approved" if approve else "rejected"), note, now_utc()
    old, app.status = app.status, ("ready_to_submit" if approve else "preparing")
    add_event(db, app, "approval_" + req.status, note or ("Approved by you. Nothing has been submitted." if approve else "Sent back for changes."), old, app.status)

def confirm_submitted(db: Session, app: Application, when: Optional[datetime], method: str) -> None:
    if app.status in ("rejected", "withdrawn", "archived", "offer"):
        raise AppError(409, "invalid_transition", "This application is already closed.")
    req = pending_request(db, app)
    if req is not None:
        raise AppError(409, "approval_pending", "Decide the pending approval request first.")
    old, app.status, app.submitted_at = app.status, "submitted", when or now_utc()
    add_event(db, app, "submitted_confirmed", f"You confirmed you submitted this application{(' via ' + method) if method else ''}.", old, "submitted", method=method)
