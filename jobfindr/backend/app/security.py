import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from .config import settings

_ph = PasswordHasher()
DUMMY_HASH = _ph.hash("dummy-password-for-timing")
COMMON = {"password123", "1234567890", "qwertyuiop", "password1234", "letmein1234"}

def hash_password(password: str) -> str:
    return _ph.hash(password)

def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False

def validate_password_strength(password: str) -> None:
    if len(password) < 10:
        raise ValueError("Password must be at least 10 characters long.")
    if len(password) > 200 or len(set(password)) < 4 or password.lower() in COMMON:
        raise ValueError("Choose a less guessable password.")

def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()

def new_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(32)
    return raw, sha256(raw)

def create_access_token(user_id: uuid.UUID, session_id: uuid.UUID) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "sid": str(session_id), "type": "access", "iat": now,
               "exp": now + timedelta(minutes=settings.access_token_minutes)}
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")

def decode_access_token(token: str) -> dict:
    data = jwt.decode(token, settings.secret_key, algorithms=["HS256"], options={"require": ["exp", "sub", "sid"]})
    if data.get("type") != "access":
        raise jwt.InvalidTokenError("wrong token type")
    return data
