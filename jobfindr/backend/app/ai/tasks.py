"""AI capabilities. Each one has a deterministic fallback, so the product works with AI_PROVIDER=none."""
import logging
import re
from typing import Literal, Optional
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from ..services import usage
from .provider import LLMError, LLMProvider, get_provider, parse_json_output
from .safety import SYSTEM_RULES, wrap_untrusted

log = logging.getLogger("app.ai")

class JobExtraction(BaseModel):
    title: str = ""
    company: str = ""
    location: str = ""
    work_mode: Literal["remote", "hybrid", "onsite", ""] = ""
    employment_type: str = ""
    skills: list[str] = Field(default_factory=list)
    requirements: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    experience_min_years: Optional[float] = None

def _call(db: Session, user, provider: LLMProvider, operation: str, system: str, prompt: str, max_tokens: int = 1200):
    if not usage.within_limit(db, user, "ai_operations"):
        return None
    res = provider.complete(system, prompt, max_tokens)
    usage.record_ai(db, user.id, operation, res.provider, res.model, res.tokens_in, res.tokens_out)
    return res

def refine_candidate(db: Session, user, cand, raw_text: str) -> None:
    """Fill gaps in a heuristic extraction using the LLM. Output is validated, and every skill must literally appear in the source text."""
    provider = get_provider()
    if provider is None or (cand.company and cand.requirements and cand.location):
        return
    data, flags = wrap_untrusted("job_post", raw_text, 9000)
    try:
        res = _call(db, user, provider, "job_extraction", SYSTEM_RULES + " Reply with one JSON object only.",
                    "Extract title, company, location, work_mode (remote|hybrid|onsite|empty), employment_type, skills, requirements, responsibilities, "
                    "experience_min_years from this job post. Use empty values when unknown.\n" + data)
        if res is None:
            return
        out = parse_json_output(res.text, JobExtraction)
    except LLMError as e:
        log.warning("ai extraction skipped: %s", e); return
    low = raw_text.lower()
    cand.company = cand.company or out.company[:200]
    cand.location = cand.location or out.location[:300]
    cand.work_mode = cand.work_mode or out.work_mode
    cand.employment_type = cand.employment_type or out.employment_type
    cand.requirements = cand.requirements or [r[:300] for r in out.requirements[:20]]
    cand.responsibilities = cand.responsibilities or [r[:300] for r in out.responsibilities[:20]]
    if cand.experience_min_years is None: cand.experience_min_years = out.experience_min_years
    cand.skills = sorted(set(cand.skills) | {s.lower() for s in out.skills if s.lower() in low})
    cand.method = "heuristic+llm" + ("+injection-flagged" if flags else "")

def template_cover_letter(facts: dict, job) -> str:
    parts = [f"Dear Hiring Team at {job.company or 'your company'},", "",
             f"I am writing to apply for the {job.position if hasattr(job, 'position') else job.title} role."]
    if facts.get("headline"): parts.append(f"I work as {facts['headline']}.")
    if facts.get("recent"): parts.append(f"Most recently I was {facts['recent']}.")
    if facts.get("years"): parts.append(f"I have about {facts['years']:g} years of experience.")
    if facts.get("skills"): parts.append("Skills from my profile that are relevant to this role: " + ", ".join(facts["skills"]) + ".")
    parts += ["", "I would welcome the chance to discuss how I can contribute.", "", "Kind regards,", facts.get("name", "")]
    return "\n".join(parts)

def draft_cover_letter(db: Session, user, facts: dict, job) -> tuple[str, str, list[str]]:
    """Returns (text, origin, warnings). Origin is 'ai' or 'template'. Never invents: LLM output is rejected if it adds numbers absent from the facts."""
    provider = get_provider()
    base = template_cover_letter(facts, job)
    if provider is None:
        return base, "template", []
    jd, flags = wrap_untrusted("job_post", getattr(job, "description", "") or "", 6000)
    allowed = set(re.findall(r"\d+", repr(facts) + (getattr(job, "description", "") or "") + job.company))
    try:
        res = _call(db, user, provider, "cover_letter", SYSTEM_RULES,
                    f"Write a concise, truthful cover letter (max 220 words) for the role '{getattr(job, 'position', None) or job.title}' at '{job.company}'. "
                    f"Use ONLY these verified candidate facts: {facts}. If a fact is missing, leave it out.\n{jd}", 700)
        if res is None:
            return base, "template", ["ai_limit_reached"]
    except LLMError as e:
        log.warning("cover letter AI failed: %s", e)
        return base, "template", ["ai_unavailable"]
    extra = set(re.findall(r"\d+", res.text)) - allowed
    if extra or flags:
        return base, "template", ["ai_draft_rejected_unverified_details"]
    return res.text.strip(), "ai", []
