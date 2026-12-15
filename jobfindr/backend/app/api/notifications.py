import uuid
from datetime import datetime, timezone
from typing import Literal, Optional
from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from ..deps import CurrentUser, DB, owned, page_params
from ..errors import AppError
from ..models import Notification
from ..services import notifications as svc, usage

router = APIRouter(prefix="/notifications", tags=["notifications"])

class ChannelsIn(BaseModel):
    in_app: bool = True
    email: bool = False
    telegram: bool = False

class PrefsIn(BaseModel):
    channels: Optional[ChannelsIn] = None
    frequency: Optional[Literal["instant", "daily", "weekly"]] = None
    min_score: Optional[int] = Field(None, ge=0, le=100)
    categories: Optional[list[str]] = Field(None, max_length=20)
    remote_only: Optional[bool] = None
    quiet_start: Optional[int] = Field(None, ge=0, le=23)
    quiet_end: Optional[int] = Field(None, ge=0, le=23)
    telegram_chat_id: Optional[str] = Field(None, max_length=40, pattern=r"^-?\d*$")
    clear_quiet_hours: bool = False

def pout(p) -> dict:
    return {"channels": p.channels, "frequency": p.frequency, "min_score": p.min_score, "categories": p.categories, "remote_only": p.remote_only,
            "quiet_start": p.quiet_start, "quiet_end": p.quiet_end, "telegram_chat_id": p.telegram_chat_id}

@router.get("/preferences")
def get_prefs(user: CurrentUser, db: DB):
    p = svc.prefs_for(db, user.id); db.commit(); return pout(p)

@router.put("/preferences")
def put_prefs(body: PrefsIn, user: CurrentUser, db: DB):
    p = svc.prefs_for(db, user.id)
    data = body.model_dump(exclude_unset=True, exclude={"clear_quiet_hours"})
    if "channels" in data and data["channels"]:
        allowed = usage.user_plan(db, user).limits.get("channels", ["in_app", "email", "telegram"])
        bad = [c for c, on in data["channels"].items() if on and c not in allowed]
        if bad: raise AppError(403, "plan_limit_reached", f"Your plan does not include these channels: {', '.join(bad)}.")
        p.channels = data.pop("channels")
    for k, v in data.items(): setattr(p, k, v)
    if body.clear_quiet_hours: p.quiet_start = p.quiet_end = None
    db.commit()
    return pout(p)

@router.get("")
def list_(user: CurrentUser, db: DB, unread_only: bool = False, limit: int = 30, offset: int = 0):
    limit, offset = page_params(limit, offset)
    stmt = select(Notification).where(Notification.user_id == user.id)
    if unread_only: stmt = stmt.where(Notification.read_at.is_(None))
    rows = db.scalars(stmt.order_by(Notification.created_at.desc()).limit(limit).offset(offset))
    return [{"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "link": n.link, "data": n.data, "read": n.read_at is not None, "created_at": n.created_at} for n in rows]

@router.get("/unread-count")
def unread(user: CurrentUser, db: DB):
    return {"count": db.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))) or 0}

@router.post("/read-all", status_code=204)
def read_all(user: CurrentUser, db: DB):
    db.execute(update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None)).values(read_at=datetime.now(timezone.utc))); db.commit()

@router.post("/{nid}/read", status_code=204)
def read_one(nid: uuid.UUID, user: CurrentUser, db: DB):
    n = owned(db, Notification, nid, user, "Notification"); n.read_at = n.read_at or datetime.now(timezone.utc); db.commit()
