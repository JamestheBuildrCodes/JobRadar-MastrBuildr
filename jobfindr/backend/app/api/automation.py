import uuid
from typing import Optional
from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select
from ..deps import CurrentUser, DB, owned
from ..models import ApprovalRequest, AutomationRule, SourceScanRun
from ..services import usage
from ..services.automation import SUPPORTED_SUBMISSION_INTEGRATIONS, AutomationConfig

router = APIRouter(prefix="/automation", tags=["automation"])

class RuleIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    enabled: bool = True
    config: AutomationConfig = Field(default_factory=AutomationConfig)

class RulePatch(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=120)
    enabled: Optional[bool] = None
    config: Optional[AutomationConfig] = None

def rout(r: AutomationRule) -> dict:
    return {"id": r.id, "name": r.name, "enabled": r.enabled, "config": r.config, "created_at": r.created_at}

@router.get("/capabilities")
def capabilities(user: CurrentUser, db: DB):
    return {"approval_required": True, "submission_integrations": SUPPORTED_SUBMISSION_INTEGRATIONS,
            "note": "Applications are prepared for your review and always need your approval. Direct submission is not available.",
            "plan_features": usage.usage_summary(db, user)["features"]}

@router.get("/rules")
def list_(user: CurrentUser, db: DB):
    return [rout(r) for r in db.scalars(select(AutomationRule).where(AutomationRule.user_id == user.id).order_by(AutomationRule.created_at))]

@router.post("/rules", status_code=201)
def create(body: RuleIn, user: CurrentUser, db: DB):
    r = AutomationRule(user_id=user.id, name=body.name.strip(), enabled=body.enabled, config=body.config.model_dump())
    db.add(r); db.commit()
    return rout(r)

@router.patch("/rules/{rule_id}")
def patch(rule_id: uuid.UUID, body: RulePatch, user: CurrentUser, db: DB):
    r = owned(db, AutomationRule, rule_id, user, "Rule")
    if body.name: r.name = body.name.strip()
    if body.enabled is not None: r.enabled = body.enabled
    if body.config is not None: r.config = body.config.model_dump()
    db.commit()
    return rout(r)

@router.delete("/rules/{rule_id}", status_code=204)
def delete(rule_id: uuid.UUID, user: CurrentUser, db: DB):
    db.delete(owned(db, AutomationRule, rule_id, user, "Rule")); db.commit()

@router.get("/history")
def history(user: CurrentUser, db: DB):
    runs = db.scalars(select(SourceScanRun).where(SourceScanRun.user_id == user.id).order_by(SourceScanRun.started_at.desc()).limit(30))
    return [{"kind": "scan", "source_id": r.source_id, "status": r.status, "at": r.started_at, "items_seen": r.items_seen, "jobs_created": r.jobs_created, "error": r.error} for r in runs]
