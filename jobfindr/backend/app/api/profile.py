import uuid
from datetime import date
from typing import Annotated, Literal, Optional
from fastapi import APIRouter
from pydantic import AnyHttpUrl, BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from ..deps import CurrentUser, DB, owned
from ..errors import AppError
from ..models import (CareerProfile, Certification, Education, Experience, ProfessionalLink, Project, Skill)
from ..services.skills import category_of, normalize_skill

router = APIRouter(prefix="/profile", tags=["profile"])
S200 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
S500 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]

class ProfileIn(BaseModel):
    headline: Optional[S200] = None
    summary: Optional[Annotated[str, StringConstraints(max_length=4000)]] = None
    phone: Optional[Annotated[str, StringConstraints(max_length=40)]] = None
    location: Optional[S200] = None
    country: Optional[Annotated[str, StringConstraints(max_length=80)]] = None
    years_experience: Optional[float] = Field(None, ge=0, le=60)
    seniority: Optional[Literal["", "junior", "mid", "senior", "lead"]] = None
    desired_roles: Optional[list[S200]] = Field(None, max_length=20)
    preferred_locations: Optional[list[S200]] = Field(None, max_length=20)
    remote_preference: Optional[Literal["any", "remote_only", "hybrid", "onsite"]] = None
    employment_types: Optional[list[Literal["full_time", "part_time", "contract", "internship", "temporary", "freelance"]]] = None
    salary_min: Optional[int] = Field(None, ge=0)
    salary_max: Optional[int] = Field(None, ge=0)
    salary_currency: Optional[Annotated[str, StringConstraints(min_length=3, max_length=3)]] = None
    interests: Optional[list[S200]] = Field(None, max_length=30)
    onboarding: Optional[dict[str, bool]] = None

    @model_validator(mode="after")
    def _salary(self):
        if self.salary_min is not None and self.salary_max is not None and self.salary_min > self.salary_max:
            raise ValueError("salary_min cannot exceed salary_max")
        return self

class ExperienceIn(BaseModel):
    company: S200
    title: S200
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    is_current: bool = False
    description: Annotated[str, StringConstraints(max_length=4000)] = ""
    achievements: list[S500] = Field(default_factory=list, max_length=20)
    @model_validator(mode="after")
    def _dates(self):
        if self.start_date and self.end_date and self.end_date < self.start_date: raise ValueError("end_date is before start_date")
        return self

class EducationIn(BaseModel):
    institution: S200
    qualification: S200
    field: S200 = ""
    start_year: Optional[int] = Field(None, ge=1950, le=2100)
    end_year: Optional[int] = Field(None, ge=1950, le=2100)

class SkillIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    category: Optional[Literal["technical", "soft", "industry"]] = None
    level: Optional[int] = Field(None, ge=1, le=5)
    years: Optional[float] = Field(None, ge=0, le=60)

class CertificationIn(BaseModel):
    name: S200
    issuer: S200 = ""
    issued_on: Optional[date] = None
    expires_on: Optional[date] = None
    url: Optional[AnyHttpUrl] = None

class ProjectIn(BaseModel):
    name: S200
    description: Annotated[str, StringConstraints(max_length=4000)] = ""
    url: Optional[AnyHttpUrl] = None
    skills: list[S200] = Field(default_factory=list, max_length=30)

class LinkIn(BaseModel):
    kind: Literal["linkedin", "github", "website", "portfolio", "other"] = "other"
    url: AnyHttpUrl
    label: S200 = ""

CHILDREN = {"experiences": (Experience, ExperienceIn), "education": (Education, EducationIn), "skills": (Skill, SkillIn),
            "certifications": (Certification, CertificationIn), "projects": (Project, ProjectIn), "links": (ProfessionalLink, LinkIn)}

def ser(o) -> dict:
    return {c.name: getattr(o, c.name) for c in o.__table__.columns if c.name != "user_id"}

def clean(data: dict) -> dict:
    return {k: (str(v) if k == "url" and v is not None else ("" if k == "url" else v)) for k, v in data.items()}

def get_profile(db, user) -> CareerProfile:
    p = db.scalar(select(CareerProfile).where(CareerProfile.user_id == user.id))
    if p is None:
        p = CareerProfile(user_id=user.id); db.add(p); db.flush()
    return p

@router.get("")
def read(user: CurrentUser, db: DB):
    out = ser(get_profile(db, user))
    for name, (model, _) in CHILDREN.items():
        out[name] = [ser(r) for r in db.scalars(select(model).where(model.user_id == user.id).order_by(model.created_at))]
    return out

@router.put("")
def update(body: ProfileIn, user: CurrentUser, db: DB):
    p = get_profile(db, user)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(p, k, v)
    if p.salary_min is not None and p.salary_max is not None and p.salary_min > p.salary_max:
        raise AppError(422, "validation_error", "salary_min cannot exceed salary_max")
    db.commit()
    return ser(p)

def _mount(name: str, model, schema):
    @router.get(f"/{name}", name=f"list_{name}")
    def list_(user: CurrentUser, db: DB):
        return [ser(r) for r in db.scalars(select(model).where(model.user_id == user.id).order_by(model.created_at))]

    @router.post(f"/{name}", status_code=201, name=f"create_{name}")
    def create(body: schema, user: CurrentUser, db: DB):
        data = clean(body.model_dump())
        if model is Skill:
            data["normalized_name"] = normalize_skill(data["name"]); data["category"] = data.get("category") or category_of(data["name"])
        obj = model(user_id=user.id, **data)
        try:
            with db.begin_nested():
                db.add(obj); db.flush()
        except IntegrityError:
            raise AppError(409, "duplicate", "This entry already exists.")
        db.commit()
        return ser(obj)

    @router.patch(f"/{name}/{{item_id}}", name=f"update_{name}")
    def patch(item_id: uuid.UUID, body: schema, user: CurrentUser, db: DB):
        obj = owned(db, model, item_id, user, name[:-1].capitalize())
        for k, v in clean(body.model_dump()).items():
            setattr(obj, k, v)
        if model is Skill:
            obj.normalized_name = normalize_skill(obj.name)
        try:
            db.flush()
        except IntegrityError:
            db.rollback(); raise AppError(409, "duplicate", "This entry already exists.")
        db.commit()
        return ser(obj)

    @router.delete(f"/{name}/{{item_id}}", status_code=204, name=f"delete_{name}")
    def delete(item_id: uuid.UUID, user: CurrentUser, db: DB):
        db.delete(owned(db, model, item_id, user, name[:-1].capitalize())); db.commit()

for _n, (_m, _s) in CHILDREN.items():
    _mount(_n, _m, _s)
