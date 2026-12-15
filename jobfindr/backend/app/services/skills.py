"""Skill taxonomy and normalisation. Extraction is a word-boundary match against a curated list: transparent, not statistical."""
import re

ALIASES = {"js": "javascript", "ts": "typescript", "node": "node.js", "nodejs": "node.js", "reactjs": "react", "react.js": "react",
           "vue.js": "vue", "postgres": "postgresql", "k8s": "kubernetes", "golang": "go", "ml": "machine learning", "ai": "artificial intelligence",
           "ms excel": "excel", "microsoft excel": "excel", "gsuite": "google workspace", "g suite": "google workspace", "ux design": "ux",
           "customer service": "customer support", "copy writing": "copywriting", "search engine optimization": "seo", "pm": "project management"}
TECH = ["python", "javascript", "typescript", "java", "go", "rust", "c#", "c++", "php", "ruby", "swift", "kotlin", "sql", "postgresql", "mysql",
        "mongodb", "redis", "react", "vue", "angular", "next.js", "node.js", "django", "flask", "fastapi", "spring", "docker", "kubernetes",
        "aws", "azure", "gcp", "terraform", "linux", "git", "graphql", "rest", "api", "html", "css", "tailwind", "figma", "tableau", "power bi",
        "excel", "pandas", "machine learning", "data analysis", "testing", "ci/cd", "wordpress", "shopify", "devops"]
BUSINESS = ["customer support", "customer success", "zendesk", "crm", "hubspot", "salesforce", "seo", "copywriting", "content writing", "technical writing",
            "editing", "proofreading", "social media", "community management", "email marketing", "ppc", "google ads", "google analytics", "content marketing",
            "project management", "scheduling", "calendar management", "travel planning", "data entry", "bookkeeping", "notion", "slack", "asana", "trello",
            "google workspace", "microsoft office", "transcription", "research", "lead generation", "sales", "negotiation", "recruiting", "accounting", "video editing"]
SOFT = ["communication", "leadership", "teamwork", "problem solving", "time management", "attention to detail", "adaptability", "organisation", "organization", "collaboration"]
TAXONOMY = sorted(set(TECH + BUSINESS + SOFT), key=len, reverse=True)
_PATTERNS = [(s, re.compile(r"(?<![\w+#.])" + re.escape(s) + r"(?![\w+#]|\.\w)", re.I)) for s in TAXONOMY]
_ALIAS_PATTERNS = [(a, c, re.compile(r"(?<![\w+#.])" + re.escape(a) + r"(?![\w+#]|\.\w)", re.I)) for a, c in ALIASES.items() if len(a) > 2]

def normalize_skill(name: str) -> str:
    n = re.sub(r"\s+", " ", name.strip().lower())
    return ALIASES.get(n, n)

def category_of(skill: str) -> str:
    n = normalize_skill(skill)
    return "technical" if n in TECH else "soft" if n in SOFT else "industry" if n in BUSINESS else "technical"

def extract_skills(text: str) -> list[str]:
    found: list[str] = []
    for s, pat in _PATTERNS:
        if pat.search(text):
            found.append(s)
    for alias, canon, pat in _ALIAS_PATTERNS:
        if canon not in found and pat.search(text):
            found.append(canon)
    return sorted(set(found))
