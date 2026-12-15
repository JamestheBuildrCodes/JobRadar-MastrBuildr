from fastapi import APIRouter
from . import analytics, applications, approvals, auth, automation, cvs, jobs, matches, notifications, profile, sources, users

router = APIRouter()
for module in (auth, users, profile, cvs, sources, jobs, matches, applications, approvals, automation, notifications, analytics):
    router.include_router(module.router)
