import uuid
from typing import Optional
from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from ..audit import audit
from ..deps import CurrentUser, DB, owned
from ..models import Application, ApprovalRequest, Resume
from ..services import applications as svc

router = APIRouter(prefix="/approvals", tags=["approvals"])

class Decision(BaseModel):
    note: str = Field("", max_length=2000)

class EditIn(BaseModel):
    cover_letter: Optional[str] = Field(None, max_length=12000)
    application_email: Optional[str] = Field(None, max_length=12000)
    resume_id: Optional[uuid.UUID] = None

def rout(r: ApprovalRequest) -> dict:
    return {"id": r.id, "application_id": r.application_id, "status": r.status, "package": r.package, "destination": r.destination,
            "created_at": r.created_at, "decided_at": r.decided_at, "decision_note": r.decision_note,
            "notice": "Approving marks the package ready. Job Findr does not submit applications: apply on the destination page, then confirm it."}

@router.get("")
def list_(user: CurrentUser, db: DB, status: str = "pending"):
    return [rout(r) for r in db.scalars(select(ApprovalRequest).where(ApprovalRequest.user_id == user.id, ApprovalRequest.status == status).order_by(ApprovalRequest.created_at.desc()))]

@router.get("/{req_id}")
def read(req_id: uuid.UUID, user: CurrentUser, db: DB):
    return rout(owned(db, ApprovalRequest, req_id, user, "Approval request"))

@router.patch("/{req_id}")
def edit(req_id: uuid.UUID, body: EditIn, user: CurrentUser, db: DB):
    r = owned(db, ApprovalRequest, req_id, user, "Approval request")
    a = owned(db, Application, r.application_id, user, "Application")
    if r.status != "pending": return rout(r)
    if body.resume_id: owned(db, Resume, body.resume_id, user, "CV"); a.resume_id = body.resume_id
    if body.cover_letter is not None: a.cover_letter, a.cover_letter_origin = body.cover_letter, "user_edited"
    if body.application_email is not None: a.application_email = body.application_email
    r.package = svc.build_package(db, a); svc.add_event(db, a, "approval_edited", "Package edited before approval.")
    db.commit()
    return rout(r)

@router.post("/{req_id}/approve")
def approve(req_id: uuid.UUID, body: Decision, request: Request, user: CurrentUser, db: DB):
    r = owned(db, ApprovalRequest, req_id, user, "Approval request")
    a = owned(db, Application, r.application_id, user, "Application")
    svc.decide(db, a, r, True, body.note); audit(db, user.id, "approval.approved", request, "application", a.id); db.commit()
    return rout(r)

@router.post("/{req_id}/reject")
def reject(req_id: uuid.UUID, body: Decision, request: Request, user: CurrentUser, db: DB):
    r = owned(db, ApprovalRequest, req_id, user, "Approval request")
    a = owned(db, Application, r.application_id, user, "Application")
    svc.decide(db, a, r, False, body.note); audit(db, user.id, "approval.rejected", request, "application", a.id); db.commit()
    return rout(r)
