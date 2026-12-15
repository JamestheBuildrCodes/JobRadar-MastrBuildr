from datetime import datetime, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from ..errors import AppError
from ..models import AIUsageRecord, JobSource, Plan, Resume, Subscription, UsageCounter, User

# Development defaults for configurable limits. These are NOT pricing: edit rows in `plans` to change them.
DEFAULT_PLANS = {
    "free": {"name": "Free", "default": True, "limits": {"sources": 5, "resumes": 3, "ai_operations": 50, "job_matches": 500, "applications_prepared": 5, "channels": ["in_app", "email"], "automation": True}},
    "pro": {"name": "Pro", "default": False, "limits": {"sources": 50, "resumes": 20, "ai_operations": 2000, "job_matches": 20000, "applications_prepared": 200, "channels": ["in_app", "email", "telegram"], "automation": True}},
    "team": {"name": "Team", "default": False, "limits": {"sources": 200, "resumes": 100, "ai_operations": 20000, "job_matches": 200000, "applications_prepared": 2000, "channels": ["in_app", "email", "telegram"], "automation": True}},
}

def ensure_default_plans(db: Session) -> None:
    existing = {p.code for p in db.scalars(select(Plan))}
    for code, d in DEFAULT_PLANS.items():
        if code not in existing:
            db.add(Plan(code=code, name=d["name"], limits=d["limits"], is_default=d["default"]))
    db.flush()

def period() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")

def user_plan(db: Session, user: User) -> Plan:
    plan = db.scalar(select(Plan).join(Subscription, Subscription.plan_id == Plan.id)
                     .where(Subscription.user_id == user.id, Subscription.status == "active").limit(1))
    if plan is None:
        ensure_default_plans(db)
        plan = db.scalar(select(Plan).where(Plan.is_default.is_(True)))
    return plan

def get_count(db: Session, user_id, metric: str) -> int:
    row = db.scalar(select(UsageCounter).where(UsageCounter.user_id == user_id, UsageCounter.metric == metric, UsageCounter.period == period()))
    return row.count if row else 0

def static_count(db: Session, user_id, metric: str) -> int:
    model = {"sources": JobSource, "resumes": Resume}[metric]
    return db.scalar(select(func.count()).select_from(model).where(model.user_id == user_id)) or 0

def check_limit(db: Session, user: User, metric: str, amount: int = 1) -> None:
    limit = user_plan(db, user).limits.get(metric)
    if limit is None:
        return
    used = static_count(db, user.id, metric) if metric in ("sources", "resumes") else get_count(db, user.id, metric)
    if used + amount > limit:
        raise AppError(403, "plan_limit_reached", f"Your plan allows {limit} {metric.replace('_', ' ')}. Upgrade or remove some to continue.", {"metric": metric, "limit": limit, "used": used})

def within_limit(db: Session, user: User, metric: str) -> bool:
    try:
        check_limit(db, user, metric); return True
    except AppError:
        return False

def increment(db: Session, user_id, metric: str, amount: int = 1) -> None:
    row = db.scalar(select(UsageCounter).where(UsageCounter.user_id == user_id, UsageCounter.metric == metric, UsageCounter.period == period()).with_for_update())
    if row is None:
        db.add(UsageCounter(user_id=user_id, metric=metric, period=period(), count=amount))
    else:
        row.count += amount
    db.flush()

def record_ai(db: Session, user_id, operation: str, provider: str, model: str, tin: int, tout: int) -> None:
    db.add(AIUsageRecord(user_id=user_id, operation=operation, provider=provider, model=model, tokens_in=tin, tokens_out=tout))
    increment(db, user_id, "ai_operations")

def usage_summary(db: Session, user: User) -> dict:
    plan = user_plan(db, user)
    out = {}
    for metric, limit in plan.limits.items():
        if isinstance(limit, int) and not isinstance(limit, bool):
            used = static_count(db, user.id, metric) if metric in ("sources", "resumes") else get_count(db, user.id, metric)
            out[metric] = {"used": used, "limit": limit}
    return {"plan": {"code": plan.code, "name": plan.name}, "period": period(), "usage": out, "features": {k: v for k, v in plan.limits.items() if not isinstance(v, int) or isinstance(v, bool)}}
