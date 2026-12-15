"""Heuristic job extraction: classify a collected item as a job and pull structured fields. Optional LLM refinement lives in app.ai."""
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional
from dateutil import parser as dateparser
from ..constants import CATEGORY_KEYWORDS
from .skills import extract_skills

JOB_SIGNALS = [r"\bhiring\b", r"we(?:'|’)re looking for", r"we are looking for", r"\bvacanc", r"\bapply\b", r"\bposition\b", r"responsibilit", r"requirements?\b",
               r"qualifications", r"full[- ]time", r"part[- ]time", r"\bsalary\b", r"job description", r"years of experience", r"\brole\b", r"join our team", r"\bopening\b", r"\bcandidate"]
ROLE_WORDS = r"(developer|engineer|manager|assistant|writer|designer|analyst|specialist|agent|representative|executive|coordinator|officer|lead|consultant|editor|marketer|administrator|support|associate)"
CURRENCIES = {"$": "USD", "£": "GBP", "€": "EUR"}
COUNTRIES = {"nigeria": "Nigeria", "kenya": "Kenya", "ghana": "Ghana", "south africa": "South Africa", "united kingdom": "United Kingdom", "uk": "United Kingdom",
             "united states": "United States", "usa": "United States", "us": "United States", "canada": "Canada", "germany": "Germany", "france": "France", "spain": "Spain",
             "netherlands": "Netherlands", "ireland": "Ireland", "india": "India", "egypt": "Egypt", "uganda": "Uganda", "rwanda": "Rwanda", "australia": "Australia", "portugal": "Portugal",
             "lagos": "Nigeria", "abuja": "Nigeria", "nairobi": "Kenya", "accra": "Ghana", "london": "United Kingdom", "berlin": "Germany", "cape town": "South Africa"}

@dataclass
class JobCandidate:
    title: str = ""
    company: str = ""
    description: str = ""
    responsibilities: list = field(default_factory=list)
    requirements: list = field(default_factory=list)
    experience_min_years: Optional[float] = None
    seniority: str = ""
    location: str = ""
    country: str = ""
    work_mode: str = ""
    employment_type: str = ""
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    salary_currency: str = ""
    salary_period: str = ""
    deadline: Optional[date] = None
    published_at: Optional[datetime] = None
    application_url: str = ""
    source_url: str = ""
    skills: list = field(default_factory=list)
    category: str = "other"
    method: str = "heuristic"

def looks_like_job(title: str, text: str) -> bool:
    blob = f"{title}\n{text}".lower()
    hits = sum(1 for p in JOB_SIGNALS if re.search(p, blob))
    return hits >= 3 or (hits >= 2 and re.search(ROLE_WORDS, title.lower()) is not None)

def split_title(raw: str) -> tuple[str, str]:
    t = re.sub(r"^[^\w]+", "", raw.strip())
    t = re.sub(r"^(?:hiring|we(?:'|’)re hiring|now hiring|job|vacancy|urgent)\s*[:\-–!]*\s*", "", t, flags=re.I)
    for pat in (r"^(?P<t>.+?)\s+(?:at|@)\s+(?P<c>[A-Z0-9].{1,60})$", r"^(?P<c>.+?)\s+is hiring\s+(?:an?\s+)?(?P<t>.+)$",
                r"^(?P<t>.+?)\s+[|–—]\s+(?P<c>[^|–—]{2,60})$", r"^(?P<c>[^:]{2,50}):\s*(?P<t>.+)$"):
        m = re.match(pat, t)
        if m:
            c = m.group("c").strip(" -–|")
            if c.lower() not in {"remote", "hiring", "job", "jobs", "new job", "urgent", "apply"} and re.search(ROLE_WORDS, m.group("t").lower() + " " + t.lower()):
                return m.group("t").strip(), c
    return t.strip(), ""

def _num(s: str, k: Optional[str]) -> int:
    v = float(s.replace(",", ""))
    return int(v * 1000) if k else int(v)

def parse_salary(text: str):
    m = re.search(r"(?P<cur>[$£€])\s?(?P<a>\d[\d,]*(?:\.\d+)?)\s?(?P<ak>[kK])?\s*(?:-|–|—|to)\s*[$£€]?\s?(?P<b>\d[\d,]*(?:\.\d+)?)\s?(?P<bk>[kK])?", text)
    cur = CURRENCIES.get(m.group("cur")) if m else None
    if not m:
        m = re.search(r"\b(?P<cur>USD|EUR|GBP|NGN|KES|GHS|ZAR|CAD|AUD)\s?(?P<a>\d[\d,]*)\s?(?P<ak>[kK])?\s*(?:-|–|—|to)\s*(?P<b>\d[\d,]*)\s?(?P<bk>[kK])?", text)
        cur = m.group("cur") if m else None
    if not m:
        return None, None, "", ""
    lo, hi = _num(m.group("a"), m.group("ak")), _num(m.group("b"), m.group("bk") or (m.group("ak") if m.group("ak") else None))
    window = text[m.end(): m.end() + 40].lower()
    period = "hour" if re.search(r"hour|/hr|/h\b|hourly", window) else "month" if re.search(r"month|/mo\b|monthly", window) else "year" if re.search(r"year|annum|/yr|annual", window) else ""
    if not period:
        period = "year" if lo >= 10000 else ("hour" if hi < 200 else "")
    return min(lo, hi), max(lo, hi), cur or "", period

def _section(text: str, heading_re: str) -> list[str]:
    lines, out, on = text.split("\n"), [], False
    for ln in lines:
        s = ln.strip()
        if re.match(heading_re, s, re.I):
            on = True; continue
        if on:
            if not s:
                if out: break
                continue
            if re.match(r"^(requirements?|qualifications|responsibilities|benefits|about|what we offer|how to apply|skills)\b", s, re.I):
                break
            out.append(re.sub(r"^[-•*·\d.)]+\s*", "", s))
    return out[:25]

def detect_work_mode(blob: str) -> str:
    b = blob.lower()
    if re.search(r"\bhybrid\b", b): return "hybrid"
    if re.search(r"\b(remote|work from home|wfh|fully distributed)\b", b) and not re.search(r"(not|no|non)[- ]remote", b): return "remote"
    if re.search(r"\b(on-?site|in[- ]office|in-person)\b", b): return "onsite"
    return ""

def detect_country(location: str) -> str:
    low = location.lower()
    for key in sorted(COUNTRIES, key=len, reverse=True):
        if re.search(rf"\b{re.escape(key)}\b", low):
            return COUNTRIES[key]
    return ""

def categorize(title: str, text: str) -> str:
    t, b = title.lower(), (title + " " + text[:1500]).lower()
    for cat, kws in CATEGORY_KEYWORDS.items():
        if any(k in t for k in kws): return cat
    best, score = "other", 0
    for cat, kws in CATEGORY_KEYWORDS.items():
        n = sum(b.count(k) for k in kws)
        if n > score: best, score = cat, n
    return best

def seniority_of(title: str, text: str) -> str:
    t = title.lower()
    if re.search(r"\b(lead|principal|staff|head of|director)\b", t): return "lead"
    if re.search(r"\b(senior|sr\.?)\b", t): return "senior"
    if re.search(r"\b(junior|jr\.?|entry[- ]level|graduate|intern(ship)?|trainee)\b", t): return "junior"
    if re.search(r"\bmid[- ]level\b", t + " " + text[:600].lower()): return "mid"
    return ""

def employment_of(blob: str) -> str:
    b = blob.lower()
    for pat, val in ((r"\bintern(ship)?\b", "internship"), (r"part[- ]time", "part_time"), (r"full[- ]time", "full_time"), (r"\bfreelance\b", "freelance"), (r"\b(contract|contractor)\b", "contract"), (r"\btemporary\b", "temporary")):
        if re.search(pat, b): return val
    return ""

def extract_candidate(item) -> Optional[JobCandidate]:
    s = item.structured or {}
    text = item.text or ""
    if not s and not looks_like_job(item.title, text):
        return None
    c = JobCandidate(source_url=item.url, application_url=item.url, published_at=item.published_at, description=text[:20000])
    title, company = split_title(str(s.get("title") or item.title))
    c.title = title[:300]
    org = s.get("hiringOrganization")
    c.company = (org.get("name") if isinstance(org, dict) else org) or company
    if not c.company:
        m = re.search(r"^\s*(?:company|employer)\s*[:\-]\s*(.+)$", text, re.I | re.M)
        c.company = m.group(1).strip()[:200] if m else ""
    c.company = str(c.company).strip()[:200]
    # location
    loc = ""
    jl = s.get("jobLocation")
    if isinstance(jl, list) and jl: jl = jl[0]
    if isinstance(jl, dict):
        addr = jl.get("address") or {}
        if isinstance(addr, dict):
            loc = ", ".join(str(addr[k]) for k in ("addressLocality", "addressRegion", "addressCountry") if addr.get(k) and not isinstance(addr[k], dict))
    loc = loc or str(s.get("location") or "")
    if not loc:
        m = re.search(r"(?:location|📍)\s*[:\-]?\s*(.+)$", text, re.I | re.M)
        loc = m.group(1).strip() if m else ""
    c.location = loc[:300]
    c.country = detect_country(c.location)
    c.work_mode = "remote" if s.get("jobLocationType") == "TELECOMMUTE" else (s.get("work_mode") or detect_work_mode(f"{c.title}\n{c.location}\n{text}"))
    emp = str(s.get("employment_type") or s.get("employmentType") or "")
    c.employment_type = employment_of(emp.replace("_", "-")) or employment_of(text[:1500])
    # salary
    bs = s.get("baseSalary")
    if isinstance(bs, dict) and isinstance(bs.get("value"), dict):
        v = bs["value"]
        try:
            c.salary_min, c.salary_max = int(float(v.get("minValue"))), int(float(v.get("maxValue") or v.get("minValue")))
            c.salary_currency = str(bs.get("currency", ""))[:3]
            c.salary_period = {"YEAR": "year", "MONTH": "month", "HOUR": "hour"}.get(str(v.get("unitText", "")).upper(), "")
        except (TypeError, ValueError):
            pass
    if c.salary_min is None:
        c.salary_min, c.salary_max, c.salary_currency, c.salary_period = parse_salary(text)
    # experience, seniority, deadline
    m = re.search(r"(\d{1,2})\s*\+?\s*(?:-\s*\d{1,2}\s*)?(?:years?|yrs)\b[^.\n]{0,40}experience|experience[^.\n]{0,30}?(\d{1,2})\s*\+?\s*years?", text, re.I)
    if m: c.experience_min_years = float(m.group(1) or m.group(2))
    c.seniority = seniority_of(c.title, text)
    dl = s.get("validThrough") or (re.search(r"(?:deadline|apply by|closing date|closes?(?: on)?)\W{0,3}([^\n.;]{4,30})", text, re.I) or [None, None])[1]
    if dl:
        try: c.deadline = dateparser.parse(str(dl), fuzzy=True).date()
        except (ValueError, OverflowError): pass
    c.requirements = _section(text, r"^(requirements?|qualifications|what you(?:'|’)ll need|what we(?:'|’)re looking for|must have)\W*$")
    c.responsibilities = _section(text, r"^(responsibilities|what you(?:'|’)ll do|duties|the role|key tasks)\W*$")
    c.skills = extract_skills(f"{c.title}\n{text}")
    c.category = categorize(c.title, text)
    m = re.search(r"apply\s*(?:here|at|via|now|online)?\s*[:\-]?\s*(https?://\S+)", text, re.I)
    if m: c.application_url = m.group(1).rstrip(".,)")
    return c

def validate_candidate(c: JobCandidate) -> list[str]:
    errs = []
    if len(c.title) < 3: errs.append("missing title")
    if not c.company and len(c.description) < 80: errs.append("missing company and too little description")
    if not (c.source_url or c.application_url) and len(c.description) < 80: errs.append("no URL or description")
    return errs
