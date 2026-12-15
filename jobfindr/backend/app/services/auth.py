import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from ..config import settings
from ..errors import AppError
from ..mailer import get_mailer
from ..models import (AuthToken, CareerProfile, NotificationPreference, Organization, OrganizationMember,
                      RefreshSession, Subscription, User, UserSettings)
from ..security import (DUMMY_HASH, create_access_token, hash_password, new_token, sha256,
                        validate_password_strength, verify_password)
from . import usage

def _now(): return datetime.now(timezone.utc)

def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)

def issue_token(db: Session, user: User, purpose: str, hours: int) -> str:
    raw, hashed = new_token()
    db.add(AuthToken(user_id=user.id, purpose=purpose, token_hash=hashed, expires_at=_now() + timedelta(hours=hours)))
    return raw

def send_verification(db: Session, user: User) -> None:
    raw = issue_token(db, user, "verify_email", 48)
    get_mailer().send(user.email, "Verify your Job Findr email",
                      f"Welcome to Job Findr.\n\nVerify your email: {settings.frontend_url}/app/#/verify-email?token={raw}\n\nThis link expires in 48 hours.")

def register(db: Session, email: str, password: str, full_name: str) -> User:
    email = email.strip().lower()
    try:
        validate_password_strength(password)
    except ValueError as e:
        raise AppError(422, "weak_password", str(e))
    if db.scalar(select(User.id).where(User.email == email)):
        raise AppError(409, "email_taken", "An account with this email already exists.")
    usage.ensure_default_plans(db)
    org = Organization(name=f"{full_name or email}'s workspace", personal=True)
    db.add(org); db.flush()
    user = User(email=email, password_hash=hash_password(password), full_name=full_name.strip(), organization_id=org.id)
    db.add(user); db.flush()
    db.add_all([OrganizationMember(organization_id=org.id, user_id=user.id, role="owner"),
                UserSettings(user_id=user.id), CareerProfile(user_id=user.id), NotificationPreference(user_id=user.id),
                Subscription(user_id=user.id, organization_id=org.id, plan_id=usage.user_plan(db, user).id)])
    db.flush()
    send_verification(db, user)
    return user

def start_session(db: Session, user: User, user_agent: str, family: Optional[uuid.UUID] = None) -> tuple[str, str]:
    raw, hashed = new_token()
    sess = RefreshSession(user_id=user.id, family_id=family or uuid.uuid4(), token_hash=hashed,
                          expires_at=_now() + timedelta(days=settings.refresh_token_days), user_agent=user_agent[:300])
    db.add(sess); db.flush()
    return create_access_token(user.id, sess.id), raw

def login(db: Session, email: str, password: str, user_agent: str) -> tuple[User, str, str]:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    ok = verify_password(user.password_hash if user else DUMMY_HASH, password)  # constant-ish time, no enumeration
    if not (user and ok and user.is_active):
        raise AppError(401, "invalid_credentials", "Incorrect email or password.")
    user.last_login_at = _now()
    access, refresh = start_session(db, user, user_agent)
    return user, access, refresh

def rotate(db: Session, refresh_token: str, user_agent: str) -> tuple[User, str, str]:
    sess = db.scalar(select(RefreshSession).where(RefreshSession.token_hash == sha256(refresh_token)).with_for_update())
    if sess is None:
        raise AppError(401, "invalid_refresh", "Session expired. Please sign in again.")
    if sess.revoked_at is not None:
        # Reuse of a rotated token: assume theft and end the whole family.
        db.execute(update(RefreshSession).where(RefreshSession.family_id == sess.family_id, RefreshSession.revoked_at.is_(None)).values(revoked_at=_now()))
        db.commit()
        raise AppError(401, "refresh_reuse", "Session expired. Please sign in again.")
    if _aware(sess.expires_at) < _now():
        raise AppError(401, "invalid_refresh", "Session expired. Please sign in again.")
    user = db.get(User, sess.user_id)
    if not user or not user.is_active:
        raise AppError(401, "invalid_refresh", "Account unavailable.")
    sess.revoked_at = _now()
    access, refresh = start_session(db, user, user_agent, family=sess.family_id)
    return user, access, refresh

def logout(db: Session, refresh_token: Optional[str]) -> None:
    if refresh_token:
        sess = db.scalar(select(RefreshSession).where(RefreshSession.token_hash == sha256(refresh_token)))
        if sess and sess.revoked_at is None:
            sess.revoked_at = _now()

def _consume(db: Session, raw: str, purpose: str) -> AuthToken:
    tok = db.scalar(select(AuthToken).where(AuthToken.token_hash == sha256(raw), AuthToken.purpose == purpose).with_for_update())
    if tok is None or tok.used_at is not None or _aware(tok.expires_at) < _now():
        raise AppError(400, "invalid_token", "This link is invalid or has expired.")
    tok.used_at = _now()
    return tok

def verify_email(db: Session, raw: str) -> User:
    tok = _consume(db, raw, "verify_email")
    user = db.get(User, tok.user_id)
    user.email_verified_at = _now()
    return user

def request_reset(db: Session, email: str) -> None:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user and user.is_active:
        raw = issue_token(db, user, "reset_password", 1)
        get_mailer().send(user.email, "Reset your Job Findr password",
                          f"Reset your password: {settings.frontend_url}/app/#/reset-password?token={raw}\n\nThis link expires in 1 hour. If you did not ask for it, ignore this email.")

def reset_password(db: Session, raw: str, new_password: str) -> User:
    try:
        validate_password_strength(new_password)
    except ValueError as e:
        raise AppError(422, "weak_password", str(e))
    tok = _consume(db, raw, "reset_password")
    user = db.get(User, tok.user_id)
    user.password_hash = hash_password(new_password)
    db.execute(update(RefreshSession).where(RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None)).values(revoked_at=_now()))
    return user
