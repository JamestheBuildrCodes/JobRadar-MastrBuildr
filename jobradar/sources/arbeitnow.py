import httpx
from datetime import datetime, timezone
from jobradar.core.schemas import RawJob
from jobradar.sources.base import SourceAdapter

class ArbeitnowAdapter(SourceAdapter):
    name = "arbeitnow"
    url = "https://www.arbeitnow.com/api/job-board-api"
    async def fetch(self):
        async with httpx.AsyncClient(timeout=30, headers={"User-Agent":"JobRadar/0.1"}) as c:
            r=await c.get(self.url); r.raise_for_status(); data=r.json()
        out=[]
        for x in data.get("data",[]):
            posted=None
            if x.get("created_at"):
                try: posted=datetime.fromtimestamp(int(x["created_at"]), tz=timezone.utc)
                except Exception: pass
            out.append(RawJob(self.name, str(x.get("slug") or x.get("id") or ""), x.get("title",""), x.get("company_name","Unknown"), None, x.get("url",""), x.get("location",""), "remote" if x.get("remote") else "unknown", None, None, None, None, None, x.get("description",""), x.get("tags") or [], posted))
        return out
