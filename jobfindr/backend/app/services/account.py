import logging
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from ..models import Organization, ResumeVersion, User
from ..storage import StorageError, get_storage

log = logging.getLogger("app.account")

def delete_account(db: Session, user: User) -> int:
    """Data deletion workflow: remove stored files first, then the user row (all tenant tables cascade)."""
    keys = list(db.scalars(select(ResumeVersion.storage_key).where(ResumeVersion.user_id == user.id)))
    for key in keys:
        try:
            get_storage().delete(key)
        except (StorageError, OSError):
            log.warning("could not delete stored file during account deletion")
    org_id = user.organization_id
    db.delete(user); db.flush()
    if org_id:
        db.execute(delete(Organization).where(Organization.id == org_id, Organization.personal.is_(True)))
    return len(keys)
