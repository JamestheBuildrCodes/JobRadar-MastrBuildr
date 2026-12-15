import uuid
from typing import Annotated, Optional, Type, TypeVar
import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session
from .config import settings
from .db import get_db
from .errors import AppError, not_found
from .models import RefreshSession, User
from .security import decode_access_token

bearer = HTTPBearer(auto_error=False)
DB = Annotated[Session, Depends(get_db)]
T = TypeVar("T")

def get_current_user(request: Request, db: DB, creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer)) -> User:
    if creds is None:
        raise AppError(401, "not_authenticated", "Authentication required.")
    try:
        data = decode_access_token(creds.credentials)
        user_id, sid = uuid.UUID(data["sub"]), uuid.UUID(data["sid"])
    except (jwt.PyJWTError, ValueError):
        raise AppError(401, "invalid_token", "Your session is invalid or has expired.")
    session = db.get(RefreshSession, sid)
    if session is None or session.revoked_at is not None or session.user_id != user_id:
        raise AppError(401, "session_revoked", "Your session has ended. Please sign in again.")
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AppError(401, "invalid_token", "Account unavailable.")
    if settings.require_verified_email and user.email_verified_at is None:
        raise AppError(403, "email_not_verified", "Verify your email address to continue.")
    request.state.user_id = str(user.id)
    return user

CurrentUser = Annotated[User, Depends(get_current_user)]

def owned(db: Session, model: Type[T], obj_id: uuid.UUID, user: User, what: str = "Resource") -> T:
    """Tenant-safe fetch: the row must belong to the caller, otherwise it looks like it does not exist."""
    obj = db.scalar(select(model).where(model.id == obj_id, model.user_id == user.id))
    if obj is None:
        raise not_found(what)
    return obj

def page_params(limit: int = 25, offset: int = 0) -> tuple[int, int]:
    return max(1, min(limit, 100)), max(0, offset)
