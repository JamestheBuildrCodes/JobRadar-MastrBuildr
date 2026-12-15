import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base, Entity, JSONType, dt, user_fk

class Organization(Base, Entity):
    __tablename__ = "organizations"
    name: Mapped[str] = mapped_column(String(200))
    personal: Mapped[bool] = mapped_column(Boolean, default=True)

class User(Base, Entity):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(200), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    email_verified_at: Mapped[Optional[datetime]] = dt()
    last_login_at: Mapped[Optional[datetime]] = dt()
    organization_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True)

class OrganizationMember(Base, Entity):
    __tablename__ = "organization_members"
    __table_args__ = (UniqueConstraint("organization_id", "user_id"),)
    organization_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = user_fk()
    role: Mapped[str] = mapped_column(String(20), default="owner")

class UserSettings(Base, Entity):
    __tablename__ = "user_settings"
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    locale: Mapped[str] = mapped_column(String(16), default="en")
    country: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    date_format: Mapped[str] = mapped_column(String(16), default="YYYY-MM-DD")

class RefreshSession(Base, Entity):
    __tablename__ = "refresh_sessions"
    user_id: Mapped[uuid.UUID] = user_fk()
    family_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = dt(False)
    revoked_at: Mapped[Optional[datetime]] = dt()
    user_agent: Mapped[str] = mapped_column(String(300), default="")

class AuthToken(Base, Entity):
    __tablename__ = "auth_tokens"
    user_id: Mapped[uuid.UUID] = user_fk()
    purpose: Mapped[str] = mapped_column(String(32))  # verify_email | reset_password
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = dt(False)
    used_at: Mapped[Optional[datetime]] = dt()

class Plan(Base, Entity):
    """Configurable plan limits. No prices are stored: billing is intentionally not integrated yet."""
    __tablename__ = "plans"
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    limits: Mapped[dict] = mapped_column(JSONType, default=dict)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)

class Subscription(Base, Entity):
    __tablename__ = "subscriptions"
    user_id: Mapped[uuid.UUID] = user_fk()
    organization_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True)
    plan_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("plans.id"))
    status: Mapped[str] = mapped_column(String(20), default="active")
    external_customer_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

class UsageCounter(Base, Entity):
    __tablename__ = "usage_counters"
    __table_args__ = (UniqueConstraint("user_id", "metric", "period"),)
    user_id: Mapped[uuid.UUID] = user_fk()
    metric: Mapped[str] = mapped_column(String(40))
    period: Mapped[str] = mapped_column(String(7))  # YYYY-MM
    count: Mapped[int] = mapped_column(Integer, default=0)

class AIUsageRecord(Base, Entity):
    __tablename__ = "ai_usage_records"
    user_id: Mapped[uuid.UUID] = user_fk()
    operation: Mapped[str] = mapped_column(String(40))
    provider: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(80), default="")
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)

class AuditLog(Base, Entity):
    __tablename__ = "audit_logs"
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, nullable=True, index=True)  # no FK: logs outlive account deletion
    action: Mapped[str] = mapped_column(String(60), index=True)
    entity_type: Mapped[str] = mapped_column(String(40), default="")
    entity_id: Mapped[str] = mapped_column(String(64), default="")
    ip: Mapped[str] = mapped_column(String(64), default="")
    meta: Mapped[dict] = mapped_column(JSONType, default=dict)
