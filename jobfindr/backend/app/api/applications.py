import uuid
from datetime import date, datetime
from typing import Optional
from fastapi import APIRouter, Request
from pydantic import AnyHttpUrl, BaseModel, Field
from sqlalchemy import func, select
from ..ai.provider import get_provider
from ..audit import audit
from ..constants import APPLICATION_STATUSES
from ..deps import CurrentUser, DB, owned, page_params
from ..errors import AppError
from ..models import Application, ApplicationAnswer, ApplicationEvent, ApprovalRequest, Resume
from ..services import applications as svc
from ..workers.enqueue import enqueue_prepare
from .jobs import visible_job

router = APIRouter(prefix="/applications", tags=["applications"])

class AppIn(BaseModel):
    job_id: Optional[uuid.UUID] = None
    company: str = Field("", max_length=200)
    position: str = Field("", max_length=300)
    status: str = "interested"
    resume_id: Optional[uuid.UUID] = None
    application_url: Optional[AnyHttpUrl] = None
    follow_up_on: Optional[date] = None
    notes: str = Field("", max_length=8000)

class AppPatch(BaseModel):
    company: Optional[str] = Field(None, min_length=1, max_length=200)
    position: Optional[str] = Field(None, min_length=1, max_length=300)
    resume_id: Optional[uuid.UUID] = None
    cover_letter: Optional[str] = Field(None, max_length=12000)
    application_email: Optional[str] = Field(None, max_length=12000)
    application_url: Optional[AnyHttpUrl] = None
    follow_up_on: Optional[date] = None
    notes: Optional[str] = Field(None, max_length=8000)
    interview_details: Optional[dict] = None

class StatusIn(BaseModel):
    status: str
    note: str = Field("", max_length=1000)

class SubmittedIn(BaseModel):
    confirm: bool
    method: str = Field("", max_length=100)
    submitted_at: Optional[datetime] = None

class AnswerIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    answer: str = Field("", max_length=8000)
    verified: bool = False

def aout(a: Application) -> dict:
    return {c.name: getattr(a, c.name) for c in a.__table__.columns if c.name != "user_id"}

def _check_resume(db, user, rid):
    if rid: owned(db, Resume, rid, user, "CV")

@router.post("", status_code=201)
def create(body: AppIn, user: CurrentUser, db: DB):
    if body.status not in APPLICATION_STATUSES or body.status in ("submitted", "awaiting_approval"):
        raise AppError(422, "invalid_status", "Choose a valid starting status. Submitted needs confirmation and approval needs the approval flow.")
    job = visible_job(db, user, body.job_id) if body.job_id else None
    if job and db.scalar(select(Application.id).where(Application.user_id == user.id, Application.job_id == job.id)):
        raise AppError(409, "application_exists", "You already have an application for this job.")
    if not job and not (body.company.strip() and body.position.strip()):
        raise AppError(422, "validation_error", "Provide a job or both company and position.")
    _check_resume(db, user, body.resume_id)
    a = svc.create_application(db, user, job=job, company=body.company.strip(), position=body.position.strip(), status=body.status, resume_id=body.resume_id,
                               application_url=str(body.application_url) if body.application_url else "", follow_up_on=body.follow_up_on, notes=body.notes)
    db.commit()
    return aout(a)

@router.get("")
def list_(user: CurrentUser, db: DB, status: Optional[str] = None, q: Optional[str] = None, include_archived: bool = False, limit: int = 50, offset: int = 0):
    limit, offset = page_params(limit, offset)
    stmt = select(Application).where(Application.user_id == user.id)
    if status: stmt = stmt.where(Application.status == status)
    elif not include_archived: stmt = stmt.where(Application.status != "archived")
    if q: stmt = stmt.where(Application.company.ilike(f"%{q}%") | Application.position.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Application.updated_at.desc()).limit(limit).offset(offset))
    return {"total": total, "items": [aout(a) for a in rows]}

@router.get("/{app_id}")
def read(app_id: uuid.UUID, user: CurrentUser, db: DB):
    a = owned(db, Application, app_id, user, "Application")
    req = svc.pending_request(db, a)
    return {**aout(a), "events": [{"kind": e.kind, "from_status": e.from_status, "to_status": e.to_status, "message": e.message, "at": e.created_at}
                                   for e in db.scalars(select(ApplicationEvent).where(ApplicationEvent.application_id == a.id).order_by(ApplicationEvent.created_at))],
            "answers": [{"id": x.id, "question": x.question, "answer": x.answer, "source": x.source, "verified": x.verified}
                        for x in db.scalars(select(ApplicationAnswer).where(ApplicationAnswer.application_id == a.id).order_by(ApplicationAnswer.created_at))],
            "pending_approval_id": req.id if req else None, "missing_info": svc.missing_info(db, user, a)}

@router.patch("/{app_id}")
def patch(app_id: uuid.UUID, body: AppPatch, user: CurrentUser, db: DB):
    a = owned(db, Application, app_id, user, "Application")
    data = body.model_dump(exclude_unset=True)
    if "resume_id" in data: _check_resume(db, user, data["resume_id"])
    if "cover_letter" in data: a.cover_letter_origin = "user_edited"
    for k, v in data.items():
        setattr(a, k, str(v) if k == "application_url" and v is not None else v)
    svc.add_event(db, a, "updated", "Details updated: " + ", ".join(sorted(data)))
    db.commit()
    return aout(a)

@router.post("/{app_id}/status")
def status(app_id: uuid.UUID, body: StatusIn, user: CurrentUser, db: DB):
    a = owned(db, Application, app_id, user, "Application")
    svc.set_status(db, a, body.status, body.note); db.commit()
    return aout(a)

@router.post("/{app_id}/prepare")
def prepare(app_id: uuid.UUID, user: CurrentUser, db: DB):
    a = owned(db, Application, app_id, user, "Application")
    if get_provider():  # model calls can be slow: hand them to a worker
        enqueue_prepare(a.id, user.id)
        return {"queued": True}
    out = svc.prepare(db, user, a); db.commit()
    return {"queued": False, **out, "application": aout(a)}

@router.post("/{app_id}/submit-for-approval", status_code=201)
def submit_for_approval(app_id: uuid.UUID, user: CurrentUser, db: DB):
    a = owned(db, Application, app_id, user, "Application")
    req = svc.submit_for_approval(db, user, a); db.commit()
    return {"approval_id": req.id, "status": req.status, "package": req.package}

@router.post("/{app_id}/confirm-submitted")
def confirm_submitted(app_id: uuid.UUID, body: SubmittedIn, request: Request, user: CurrentUser, db: DB):
    """The only way an application becomes 'submitted': you confirm you actually applied. Job Findr never submits for you."""
    if not body.confirm:
        raise AppError(422, "confirmation_required", "Set confirm=true to record that you submitted this application.")
    a = owned(db, Application, app_id, user, "Application")
    svc.confirm_submitted(db, a, body.submitted_at, body.method)
    audit(db, user.id, "application.submitted_confirmed", request, "application", a.id); db.commit()
    return aout(a)

@router.delete("/{app_id}", status_code=204)
def delete(app_id: uuid.UUID, user: CurrentUser, db: DB):
    db.delete(owned(db, Application, app_id, user, "Application")); db.commit()

@router.post("/{app_id}/answers", status_code=201)
def add_answer(app_id: uuid.UUID, body: AnswerIn, user: CurrentUser, db: DB):
    a = owned(db, Application, app_id, user, "Application")
    x = ApplicationAnswer(application_id=a.id, user_id=user.id, question=body.question, answer=body.answer, source="user", verified=body.verified)
    db.add(x); db.commit()
    return {"id": x.id}

@router.put("/{app_id}/answers/{answer_id}")
def update_answer(app_id: uuid.UUID, answer_id: uuid.UUID, body: AnswerIn, user: CurrentUser, db: DB):
    owned(db, Application, app_id, user, "Application")
    x = owned(db, ApplicationAnswer, answer_id, user, "Answer")
    if x.application_id != app_id: raise AppError(404, "not_found", "Answer not found.")
    x.answer, x.verified, x.source = body.answer, body.verified, "user"
    db.commit()
    return {"id": x.id, "source": x.source, "verified": x.verified}
