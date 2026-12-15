from typing import Optional
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from ..audit import audit
from ..deps import CurrentUser, DB
from ..errors import AppError
from ..models import UserSettings
from ..security import hash_password, validate_password_strength, verify_password
from ..services import account, usage
from .auth import COOKIE, user_out

router = APIRouter(tags=["users"])

class MeUpdate(BaseModel):
    full_name: Optional[str] = Field(None, max_length=200)

class PasswordChange(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)

class DeleteIn(BaseModel):
    password: str = Field(max_length=200)

class SettingsIn(BaseModel):
    timezone: Optional[str] = Field(None, max_length=64)
    locale: Optional[str] = Field(None, max_length=16)
    country: Optional[str] = Field(None, max_length=80)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    date_format: Optional[str] = Field(None, max_length=16)

def _settings_out(s: UserSettings) -> dict:
    return {k: getattr(s, k) for k in ("timezone", "locale", "country", "currency", "date_format")}

@router.get("/users/me")
def me(user: CurrentUser):
    return user_out(user)

@router.patch("/users/me")
def update_me(body: MeUpdate, user: CurrentUser, db: DB):
    if body.full_name is not None:
        user.full_name = body.full_name.strip()
    db.commit()
    return user_out(user)

@router.post("/users/me/password", status_code=204)
def change_password(body: PasswordChange, request: Request, user: CurrentUser, db: DB):
    if not verify_password(user.password_hash, body.current_password):
        raise AppError(403, "invalid_credentials", "Current password is incorrect.")
    try:
        validate_password_strength(body.new_password)
    except ValueError as e:
        raise AppError(422, "weak_password", str(e))
    user.password_hash = hash_password(body.new_password)
    audit(db, user.id, "auth.password_changed", request); db.commit()

@router.delete("/users/me", status_code=204)
def delete_me(body: DeleteIn, request: Request, response: Response, user: CurrentUser, db: DB):
    if not verify_password(user.password_hash, body.password):
        raise AppError(403, "invalid_credentials", "Password is incorrect.")
    audit(db, user.id, "account.deleted", request)
    files = account.delete_account(db, user); db.commit()
    response.delete_cookie(COOKIE, path="/api/auth")

@router.get("/settings")
def get_settings(user: CurrentUser, db: DB):
    return _settings_out(db.scalar(select(UserSettings).where(UserSettings.user_id == user.id)))

@router.patch("/settings")
def patch_settings(body: SettingsIn, user: CurrentUser, db: DB):
    s = db.scalar(select(UserSettings).where(UserSettings.user_id == user.id))
    data = body.model_dump(exclude_unset=True)
    if "timezone" in data:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        try: ZoneInfo(data["timezone"])
        except (ZoneInfoNotFoundError, ValueError): raise AppError(422, "invalid_timezone", "Unknown timezone.")
    for k, v in data.items():
        setattr(s, k, v)
    db.commit()
    return _settings_out(s)

@router.get("/settings/subscription")
def subscription(user: CurrentUser, db: DB):
    return usage.usage_summary(db, user)
