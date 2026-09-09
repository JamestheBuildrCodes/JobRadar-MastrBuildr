import httpx
from datetime import datetime, timezone
from jobradar.core.schemas import RawJob
from jobradar.sources.base import SourceAdapter

class RemoteOKAdapter(SourceAdapter):
    name = "remoteok"
    url = "https://remoteok.com/api"
    async def fetch(self):
        async with httpx.AsyncClient(timeout=30, headers={"User-Agent":"JobRadar/0.1 (+job discovery)"}) as c:
            r = await c.get(self.url); r.raise_for_status(); data = r.json()
        out=[]
        for x in data[1:]:
            if not isinstance(x, dict) or not x.get("position") or not x.get("url"): continue
            posted=None
            if x.get("date"):
                try: posted=datetime.fromisoformat(x["date"].replace("Z","+00:00"))
                except ValueError: pass
            tags=x.get("tags") or []
            out.append(RawJob(self.name, str(x.get("id")) if x.get("id") else None, x.get("position",""), x.get("company","Unknown"), x.get("company_logo"), x.get("url",""), x.get("location","Worldwide"), "remote", None, x.get("salary_min"), x.get("salary_max"), None, None, None, x.get("description", ""), tags, posted))
        return out
