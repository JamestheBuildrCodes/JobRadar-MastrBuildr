import uuid
from typing import Annotated, Literal, Optional
from fastapi import APIRouter, File, Form, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from ..audit import audit
from ..constants import CATEGORIES
from ..deps import CurrentUser, DB, owned
from ..errors import AppError, not_found
from ..models import ProfessionalLink, Resume, ResumeVersion, Skill
from ..services import cv as svc, usage
from ..services.skills import category_of, normalize_skill
from ..storage import StorageError, get_storage
from ..workers.enqueue import enqueue_parse

router = APIRouter(prefix="/cvs", tags=["cvs"])

class ResumePatch(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    category: Optional[str] = None
    is_default: Optional[bool] = None

class ParsedIn(BaseModel):
    name: str = Field("", max_length=200)
    email: str = Field("", max_length=320)
    phone: str = Field("", max_length=40)
    summary: str = Field("", max_length=2000)
    skills: list[str] = Field(default_factory=list, max_length=100)
    links: list[dict] = Field(default_factory=list, max_length=10)
    years_experience: Optional[float] = Field(None, ge=0, le=60)

def vout(v: ResumeVersion, full: bool = False) -> dict:
    d = {"version_no": v.version_no, "filename": v.filename, "content_type": v.content_type, "size_bytes": v.size_bytes, "uploaded_at": v.created_at,
         "parse_status": v.parse_status, "parse_error": v.parse_error, "confirmed_at": v.confirmed_at}
    if full:
        d.update(parsed=v.parsed, text_preview=v.extracted_text[:3000])
    return d

def rout(db, r: Resume) -> dict:
    cur = db.scalar(select(ResumeVersion).where(ResumeVersion.resume_id == r.id, ResumeVersion.version_no == r.current_version_no))
    return {"id": r.id, "title": r.title, "category": r.category, "is_default": r.is_default, "created_at": r.created_at, "current_version": vout(cur) if cur else None}

def _make_default(db, user, r: Resume):
    db.execute(update(Resume).where(Resume.user_id == user.id).values(is_default=False)); r.is_default = True

@router.post("", status_code=201)
async def upload(request: Request, user: CurrentUser, db: DB, file: UploadFile = File(...), title: str = Form("", max_length=200), category: str = Form("other")):
    if category not in CATEGORIES: raise AppError(422, "invalid_category", "Unknown CV category.")
    usage.check_limit(db, user, "resumes")
    data = await file.read(svc.settings.max_upload_bytes + 1)
    ext = svc.validate_upload(file.filename or "", data)
    r = Resume(user_id=user.id, title=title.strip() or svc.safe_filename(file.filename or "CV").rsplit(".", 1)[0], category=category)
    db.add(r); db.flush()
    if not db.scalar(select(Resume.id).where(Resume.user_id == user.id, Resume.is_default.is_(True))):
        r.is_default = True
    v = svc.add_version(db, user, r, file.filename or "cv", data, ext)
    audit(db, user.id, "cv.uploaded", request, "resume", r.id, size=len(data))
    try:
        db.commit()
    except Exception:
        db.rollback()
        try: get_storage().delete(v.storage_key)
        except (StorageError, OSError): pass
        raise
    try:
        enqueue_parse(v.id)
    except AppError:
        # The CV is already safely stored. Surface a retryable parse state rather than
        # returning an error that makes clients believe the upload itself failed.
        v.parse_status, v.parse_error = "failed", "The parsing queue is temporarily unavailable. Retry parsing."
        db.commit()
    db.refresh(v)
    return {**rout(db, r), "current_version": vout(v)}

@router.get("")
def list_(user: CurrentUser, db: DB):
    return [rout(db, r) for r in db.scalars(select(Resume).where(Resume.user_id == user.id).order_by(Resume.created_at))]

@router.get("/{resume_id}")
def read(resume_id: uuid.UUID, user: CurrentUser, db: DB):
    r = owned(db, Resume, resume_id, user, "CV")
    vs = db.scalars(select(ResumeVersion).where(ResumeVersion.resume_id == r.id).order_by(ResumeVersion.version_no.desc()))
    return {**rout(db, r), "versions": [vout(v) for v in vs]}

@router.patch("/{resume_id}")
def patch(resume_id: uuid.UUID, body: ResumePatch, user: CurrentUser, db: DB):
    r = owned(db, Resume, resume_id, user, "CV")
    if body.title is not None: r.title = body.title.strip()
    if body.category is not None:
        if body.category not in CATEGORIES: raise AppError(422, "invalid_category", "Unknown CV category.")
        r.category = body.category
    if body.is_default: _make_default(db, user, r)
    elif body.is_default is False and r.is_default: raise AppError(409, "default_required", "Choose another CV as default instead.")
    db.commit()
    return rout(db, r)

@router.post("/{resume_id}/versions", status_code=201)
async def replace(resume_id: uuid.UUID, request: Request, user: CurrentUser, db: DB, file: UploadFile = File(...)):
    r = owned(db, Resume, resume_id, user, "CV")
    data = await file.read(svc.settings.max_upload_bytes + 1)
    ext = svc.validate_upload(file.filename or "", data)
    v = svc.add_version(db, user, r, file.filename or "cv", data, ext)  # previous versions are kept
    audit(db, user.id, "cv.version_added", request, "resume", r.id)
    try:
        db.commit()
    except Exception:
        db.rollback()
        try: get_storage().delete(v.storage_key)
        except (StorageError, OSError): pass
        raise
    try:
        enqueue_parse(v.id)
    except AppError:
        v.parse_status, v.parse_error = "failed", "The parsing queue is temporarily unavailable. Retry parsing."
        db.commit()
    db.refresh(v)
    return vout(v)

def _version(db, user, resume_id, n) -> ResumeVersion:
    r = owned(db, Resume, resume_id, user, "CV")
    v = db.scalar(select(ResumeVersion).where(ResumeVersion.resume_id == r.id, ResumeVersion.version_no == n, ResumeVersion.user_id == user.id))
    if v is None: raise not_found("CV version")
    return v

@router.post("/{resume_id}/versions/{n}/retry-parse")
def retry_parse(resume_id: uuid.UUID, n: int, user: CurrentUser, db: DB):
    """Retry parsing a stored CV after a transient worker/broker failure."""
    v = _version(db, user, resume_id, n)
    if v.parse_status != "failed":
        raise AppError(409, "parse_not_retryable", "Only failed CV parses can be retried.")
    v.parse_status, v.parse_error = "pending", ""
    db.commit()
    try:
        enqueue_parse(v.id)
    except AppError:
        v.parse_status, v.parse_error = "failed", "The parsing queue is temporarily unavailable. Retry again shortly."
        db.commit()
        raise
    return vout(v)


@router.get("/{resume_id}/versions/{n}")
def version(resume_id: uuid.UUID, n: int, user: CurrentUser, db: DB):
    return vout(_version(db, user, resume_id, n), full=True)

@router.get("/{resume_id}/versions/{n}/download")
def download(resume_id: uuid.UUID, n: int, request: Request, user: CurrentUser, db: DB):
    v = _version(db, user, resume_id, n)
    try: data = get_storage().get(v.storage_key)
    except StorageError: raise not_found("File")
    audit(db, user.id, "cv.downloaded", request, "resume", resume_id); db.commit()
    return Response(data, media_type=v.content_type, headers={"Content-Disposition": f'attachment; filename="{v.filename}"', "Cache-Control": "private, no-store"})

@router.put("/{resume_id}/versions/{n}/parsed")
def confirm(resume_id: uuid.UUID, n: int, body: ParsedIn, user: CurrentUser, db: DB):
    """Save the user's corrections to the extracted data. Nothing is imported into the profile until /import is called."""
    from datetime import datetime, timezone
    v = _version(db, user, resume_id, n)
    v.parsed = {**(v.parsed or {}), **body.model_dump(), "reviewed": True}
    v.parse_status, v.confirmed_at = "confirmed", datetime.now(timezone.utc)
    db.commit()
    return vout(v, full=True)

@router.post("/{resume_id}/versions/{n}/import")
def import_to_profile(resume_id: uuid.UUID, n: int, user: CurrentUser, db: DB):
    """Add reviewed skills and links to the career profile. Existing entries are never overwritten or removed."""
    v = _version(db, user, resume_id, n)
    if v.parse_status != "confirmed":
        raise AppError(409, "review_required", "Review and confirm the extracted data before importing it.")
    have = {s.normalized_name for s in db.scalars(select(Skill).where(Skill.user_id == user.id))}
    added_skills = 0
    for name in v.parsed.get("skills", []):
        nn = normalize_skill(name)
        if nn and nn not in have:
            db.add(Skill(user_id=user.id, name=name[:100], normalized_name=nn, category=category_of(name))); have.add(nn); added_skills += 1
    urls = {l.url for l in db.scalars(select(ProfessionalLink).where(ProfessionalLink.user_id == user.id))}
    added_links = 0
    for l in v.parsed.get("links", []):
        u = str(l.get("url", ""))[:500]
        if u.startswith(("http://", "https://")) and u not in urls:
            db.add(ProfessionalLink(user_id=user.id, kind=l.get("kind", "other") if l.get("kind") in ("linkedin", "github", "website", "portfolio") else "other", url=u)); urls.add(u); added_links += 1
    db.commit()
    return {"skills_added": added_skills, "links_added": added_links}

@router.delete("/{resume_id}", status_code=204)
def delete(resume_id: uuid.UUID, request: Request, user: CurrentUser, db: DB):
    r = owned(db, Resume, resume_id, user, "CV")
    for v in db.scalars(select(ResumeVersion).where(ResumeVersion.resume_id == r.id)):
        try: get_storage().delete(v.storage_key)
        except (StorageError, OSError): pass
    was_default = r.is_default
    audit(db, user.id, "cv.deleted", request, "resume", r.id)
    db.delete(r); db.flush()
    if was_default:
        nxt = db.scalar(select(Resume).where(Resume.user_id == user.id).order_by(Resume.created_at).limit(1))
        if nxt: nxt.is_default = True
    db.commit()
