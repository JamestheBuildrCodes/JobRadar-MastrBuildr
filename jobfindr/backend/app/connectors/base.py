import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from bs4 import BeautifulSoup

class ConnectorUnavailable(Exception):
    """The connector cannot run in this deployment (e.g. missing credentials)."""

class TransientError(Exception):
    """Temporary failure worth retrying (network timeout, 5xx)."""

@dataclass
class RawItem:
    external_id: str
    url: str
    title: str
    text: str
    published_at: Optional[datetime] = None
    structured: Optional[dict] = None  # schema.org JobPosting-like data when the source provides it

class Connector:
    kind = ""
    def fetch(self, source) -> list[RawItem]:
        raise NotImplementedError

def jsonld_jobpostings(html: str) -> list[dict]:
    """Collect schema.org JobPosting objects from <script type=application/ld+json> blocks."""
    found: list[dict] = []
    soup = BeautifulSoup(html, "lxml")
    def walk(node):
        if isinstance(node, list):
            for n in node: walk(n)
        elif isinstance(node, dict):
            t = node.get("@type")
            if t == "JobPosting" or (isinstance(t, list) and "JobPosting" in t):
                found.append(node)
            for key in ("@graph", "itemListElement", "item"):
                if key in node: walk(node[key])
    for s in soup.find_all("script", type="application/ld+json"):
        try:
            walk(json.loads(s.string or s.get_text() or ""))
        except (ValueError, TypeError):
            continue
    return found
