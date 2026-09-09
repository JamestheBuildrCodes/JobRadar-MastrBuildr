import httpx
from jobradar.core.schemas import RawJob
from jobradar.sources.base import SourceAdapter

class LeverAdapter(SourceAdapter):
    """Public Lever postings adapter. Configure a company's site token."""
    def __init__(self, site_token: str, company: str | None = None):
        self.site_token=site_token; self.company=company or site_token; self.name=f"lever:{site_token}"
    async def fetch(self):
        url=f"https://api.lever.co/v0/postings/{self.site_token}?mode=json"
        async with httpx.AsyncClient(timeout=30, headers={"User-Agent":"JobRadar/0.1"}) as c:
            r=await c.get(url); r.raise_for_status(); data=r.json()
        out=[]
        for x in data:
            categories=x.get("categories") or {}
            out.append(RawJob(self.name, x.get("id"), x.get("text",""), self.company, None, x.get("hostedUrl") or x.get("applyUrl",""), categories.get("location", ""), "unknown", None, None, None, None, None, None, (x.get("descriptionPlain") or x.get("description") or ""), [], None))
        return out
