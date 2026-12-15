import uuid
from typing import Optional
from fastapi import Request
from sqlalchemy.orm import Session
from .models import AuditLog

SENSITIVE = {"password", "token", "secret", "text", "content"}

def audit(db: Session, user_id: Optional[uuid.UUID], action: str, request: Optional[Request] = None,
          entity_type: str = "", entity_id: str = "", **meta) -> None:
    """Record a sensitive operation. Metadata must never hold passwords, tokens or document contents."""
    clean = {k: v for k, v in meta.items() if k.lower() not in SENSITIVE}
    ip = request.client.host if request is not None and request.client else ""
    db.add(AuditLog(user_id=user_id, action=action, entity_type=entity_type, entity_id=str(entity_id), ip=ip, meta=clean))
