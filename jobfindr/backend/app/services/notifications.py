import logging
from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo
import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..config import settings
from ..mailer import get_mailer
from ..models import Notification, NotificationPreference, User, UserSettings
from . import usage

log = logging.getLogger("app.notify")

def prefs_for(db: Session, user_id) -> NotificationPreference:
    p = db.scalar(select(NotificationPreference).where(NotificationPreference.user_id == user_id))
    if p is None:
        p = NotificationPreference(user_id=user_id); db.add(p); db.flush()
    return p

def _tz(db: Session, user_id) -> ZoneInfo:
    s = db.scalar(select(UserSettings).where(UserSettings.user_id == user_id))
    try: return ZoneInfo(s.timezone if s else "UTC")
    except Exception: return ZoneInfo("UTC")

def in_quiet(hour: int, start: Optional[int], end: Optional[int]) -> bool:
    if start is None or end is None or start == end: return False
    return start <= hour < end if start < end else (hour >= start or hour < end)

def deliver_after(db: Session, p: NotificationPreference, user_id, now: datetime) -> datetime:
    tz = _tz(db, user_id)
    local = now.astimezone(tz)
    if p.frequency in ("daily", "weekly"):
        target = local.replace(hour=8, minute=0, second=0, microsecond=0)
        if target <= local: target += timedelta(days=1)
        if p.frequency == "weekly":
            while target.weekday() != 0: target += timedelta(days=1)
        return target.astimezone(timezone.utc)
    if in_quiet(local.hour, p.quiet_start, p.quiet_end):
        t = local.replace(minute=0, second=0, microsecond=0)
        while in_quiet(t.hour, p.quiet_start, p.quiet_end): t += timedelta(hours=1)
        return t.astimezone(timezone.utc)
    return now

def notify(db: Session, user_id, kind: str, title: str, body: str = "", link: str = "", dedupe_key: str = "", data: Optional[dict] = None,
           now: Optional[datetime] = None) -> Optional[Notification]:
    now = now or datetime.now(timezone.utc)
    p = prefs_for(db, user_id)
    ch = p.channels or {}
    if not any(ch.values()): return None
    n = Notification(user_id=user_id, kind=kind, title=title[:200], body=body, link=link[:300], dedupe_key=dedupe_key or f"{kind}:{now.isoformat()}",
                     data=data or {}, deliver_after=deliver_after(db, p, user_id, now), delivered={"in_app": now.isoformat()} if ch.get("in_app") else {})
    try:
        with db.begin_nested():
            db.add(n); db.flush()
    except IntegrityError:
        return None  # same event already notified: no duplicates
    return n

def notify_match(db: Session, user, job, match) -> Optional[Notification]:
    p = prefs_for(db, user.id)
    if match.score < p.min_score: return None
    if p.categories and job.category not in p.categories: return None
    if p.remote_only and job.work_mode != "remote": return None
    return notify(db, user.id, "job_match", f"{match.score}% match: {job.title}", f"{job.company} · {job.location or job.work_mode or 'location not stated'}",
                  f"/jobs/{job.id}", f"match:{job.id}", {"job_id": str(job.id), "score": match.score})

def _send_telegram(chat_id: str, text: str) -> bool:
    if not settings.telegram_bot_token or not chat_id: return False
    try:
        r = httpx.post(f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage", json={"chat_id": chat_id, "text": text[:3500]}, timeout=10)
        return r.status_code == 200
    except httpx.HTTPError:
        return False

def deliver_due(db: Session, now: Optional[datetime] = None) -> int:
    """Send pending email/Telegram notifications (grouped per user so a burst becomes one message). Returns notifications handled."""
    now = now or datetime.now(timezone.utc)
    due = list(db.scalars(select(Notification).where(Notification.deliver_after <= now).order_by(Notification.created_at).limit(500)))
    by_user: dict = {}
    for n in due:
        p = prefs_for(db, n.user_id); ch = p.channels or {}
        pending = [c for c in ("email", "telegram") if ch.get(c) and c not in (n.delivered or {})]
        if pending: by_user.setdefault(n.user_id, []).append((n, pending))
    handled = 0
    for uid, rows in by_user.items():
        user, p = db.get(User, uid), prefs_for(db, uid)
        lines = "\n".join(f"- {n.title} ({n.body})" for n, _ in rows[:25])
        text = f"You have {len(rows)} new update(s) on Job Findr:\n\n{lines}\n\nOpen your workspace: {settings.frontend_url}"
        for channel in ("email", "telegram"):
            if any(channel in pend for _, pend in rows):
                ok = False
                if channel == "email" and user:
                    try: get_mailer().send(user.email, f"Job Findr: {len(rows)} new update(s)", text); ok = True
                    except Exception: log.exception("email delivery failed")
                if channel == "telegram": ok = _send_telegram(p.telegram_chat_id, text)
                if ok:
                    for n, pend in rows:
                        if channel in pend: n.delivered = {**(n.delivered or {}), channel: now.isoformat()}
        handled += len(rows)
    db.flush()
    return handled
