"""Public applicant-tracking-system job board APIs (Greenhouse and Lever publish these for candidates).
Response shapes follow each vendor's public documentation; verify against a live board before relying on them."""
import html as htmllib
import json
from datetime import datetime, timezone
from .. import net
from ..services.textutil import html_to_text
from .base import Connector, RawItem, TransientError

class ATSConnector(Connector):
    kind = "ats"
    def fetch(self, source):
        provider = (source.config or {}).get("provider")
        token = source.location
        try:
            if provider == "greenhouse":
                body, _, _ = net.safe_get(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true", accept="application/json")
                return self._greenhouse(json.loads(body))
            if provider == "lever":
                body, _, _ = net.safe_get(f"https://api.lever.co/v0/postings/{token}?mode=json", accept="application/json")
                return self._lever(json.loads(body))
        except net.FetchError as e:
            if "HTTP 5" in str(e):
                raise TransientError(str(e))
            raise
        raise net.FetchError("Unsupported ATS provider.")

    @staticmethod
    def _greenhouse(data) -> list[RawItem]:
        out = []
        for j in data.get("jobs", [])[:300]:
            ts = j.get("updated_at") or j.get("first_published")
            pub = datetime.fromisoformat(ts.replace("Z", "+00:00")) if ts else None
            out.append(RawItem(external_id=f"gh-{j['id']}", url=j.get("absolute_url", ""), title=j.get("title", ""),
                               text=html_to_text(htmllib.unescape(j.get("content", ""))), published_at=pub,
                               structured={"title": j.get("title"), "location": (j.get("location") or {}).get("name", "")}))
        return out

    @staticmethod
    def _lever(data) -> list[RawItem]:
        out = []
        for j in data[:300] if isinstance(data, list) else []:
            cat = j.get("categories") or {}
            pub = datetime.fromtimestamp(j["createdAt"] / 1000, tz=timezone.utc) if j.get("createdAt") else None
            mode = {"remote": "remote", "hybrid": "hybrid", "on-site": "onsite"}.get(j.get("workplaceType", ""), "")
            text = j.get("descriptionPlain") or html_to_text(j.get("description", ""))
            for lst in j.get("lists", []):
                text += f"\n\n{lst.get('text', '')}\n" + html_to_text(lst.get("content", ""))
            out.append(RawItem(external_id=f"lever-{j['id']}", url=j.get("hostedUrl", ""), title=j.get("text", ""), text=text, published_at=pub,
                               structured={"title": j.get("text"), "location": cat.get("location", ""), "work_mode": mode, "employment_type": cat.get("commitment", "")}))
        return out
