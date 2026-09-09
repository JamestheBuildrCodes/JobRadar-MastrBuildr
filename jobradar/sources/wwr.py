import feedparser
import httpx
from email.utils import parsedate_to_datetime
from jobradar.core.schemas import RawJob
from jobradar.sources.base import SourceAdapter

class WWRAdapter(SourceAdapter):
    name = "weworkremotely"
    url = "https://weworkremotely.com/remote-jobs.rss"
    async def fetch(self):
        async with httpx.AsyncClient(timeout=30, headers={"User-Agent":"JobRadar/0.1"}) as c:
            r=await c.get(self.url); r.raise_for_status(); content=r.content
        feed=feedparser.parse(content); out=[]
        for e in feed.entries:
            posted=None
            if e.get("published"):
                try: posted=parsedate_to_datetime(e.published)
                except Exception: pass
            title=e.get("title",""); company=title.split(":",1)[0] if ":" in title else "Unknown"
            out.append(RawJob(self.name, e.get("id"), title, company, None, e.get("link",""), "Remote", "remote", None, None, None, None, None, e.get("summary",""), [], posted))
        return out
