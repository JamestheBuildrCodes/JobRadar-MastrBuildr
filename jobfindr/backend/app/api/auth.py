from typing import Optional
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, EmailStr, Field
from ..audit import audit
from ..config import settings
from ..deps import CurrentUser, DB
from ..errors import AppError
from ..ratelimit import limiter
from ..security import verify_password
from ..services import account, auth as svc

router = APIRouter(prefix="/auth", tags=["auth"])
COOKIE = "jf_refresh"

class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)
    full_name: str = Field("", max_length=200)

class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)

class RefreshIn(BaseModel):
    refresh_token: Optional[str] = None

class TokenIn(BaseModel):
    token: str = Field(max_length=200)

class ResetIn(TokenIn):
    new_password: str = Field(max_length=200)

class EmailIn(BaseModel):
    email: EmailStr

def user_out(u) -> dict:
    return {"id": str(u.id), "email": u.email, "full_name": u.full_name, "email_verified": u.email_verified_at is not None}

def _set_cookie(resp: Response, refresh: str):
    resp.set_cookie(COOKIE, refresh, httponly=True, secure=settings.cookie_secure, samesite="none" if settings.cookie_secure else "strict",
                    max_age=settings.refresh_token_days * 86400, path="/api/auth")

def _tokens(resp: Response, user, access: str, refresh: str) -> dict:
    _set_cookie(resp, refresh)
    return {"access_token": access, "refresh_token": refresh, "token_type": "bearer",
            "expires_in": settings.access_token_minutes * 60, "user": user_out(user)}

@router.post("/register", status_code=201, dependencies=[Depends(limiter("register", 10, 3600))])
def register(body: RegisterIn, request: Request, response: Response, db: DB):
    user = svc.register(db, body.email, body.password, body.full_name)
    audit(db, user.id, "auth.register", request)
    access, refresh = svc.start_session(db, user, request.headers.get("user-agent", ""))
    db.commit()
    return _tokens(response, user, access, refresh)

@router.post("/login", dependencies=[Depends(limiter("login", 10, 300))])
def login(body: LoginIn, request: Request, response: Response, db: DB):
    try:
        user, access, refresh = svc.login(db, body.email, body.password, request.headers.get("user-agent", ""))
    except AppError:
        audit(db, None, "auth.login_failed", request); db.commit()
        raise
    audit(db, user.id, "auth.login", request)
    db.commit()
    return _tokens(response, user, access, refresh)

@router.post("/refresh", dependencies=[Depends(limiter("refresh", 30, 300))])
def refresh(request: Request, response: Response, db: DB, body: RefreshIn = RefreshIn()):
    token = body.refresh_token or request.cookies.get(COOKIE)
    if not token:
        raise AppError(401, "invalid_refresh", "No session.")
    user, access, new = svc.rotate(db, token, request.headers.get("user-agent", ""))
    db.commit()
    return _tokens(response, user, access, new)

@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: DB, body: RefreshIn = RefreshIn()):
    svc.logout(db, body.refresh_token or request.cookies.get(COOKIE)); db.commit()
    response.delete_cookie(COOKIE, path="/api/auth")

@router.post("/verify-email", dependencies=[Depends(limiter("verify", 20, 300))])
def verify_email(body: TokenIn, request: Request, db: DB):
    user = svc.verify_email(db, body.token)
    audit(db, user.id, "auth.email_verified", request); db.commit()
    return {"verified": True}

@router.post("/resend-verification", status_code=202, dependencies=[Depends(limiter("resend", 5, 3600))])
def resend(user: CurrentUser, db: DB):
    if user.email_verified_at is None:
        svc.send_verification(db, user); db.commit()
    return {"sent": user.email_verified_at is None}

@router.post("/request-password-reset", status_code=202, dependencies=[Depends(limiter("reset-req", 5, 3600))])
def request_reset(body: EmailIn, db: DB):
    svc.request_reset(db, body.email); db.commit()
    return {"message": "If an account exists for that email, a reset link has been sent."}

@router.post("/reset-password", dependencies=[Depends(limiter("reset", 10, 3600))])
def reset_password(body: ResetIn, request: Request, db: DB):
    user = svc.reset_password(db, body.token, body.new_password)
    audit(db, user.id, "auth.password_reset", request); db.commit()
    return {"reset": True}
