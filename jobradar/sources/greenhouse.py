import httpx
from jobradar.core.schemas import RawJob
from jobradar.sources.base import SourceAdapter

class GreenhouseAdapter(SourceAdapter):
    """Public Greenhouse board adapter. Configure a company's board token."""
    def __init__(self, board_token: str, company: str | None = None):
        self.board_token=board_token; self.company=company or board_token; self.name=f"greenhouse:{board_token}"
    async def fetch(self):
        url=f"https://boards-api.greenhouse.io/v1/boards/{self.board_token}/jobs?content=true"
        async with httpx.AsyncClient(timeout=30, headers={"User-Agent":"JobRadar/0.1"}) as c:
            r=await c.get(url); r.raise_for_status(); data=r.json()
        return [RawJob(self.name, str(x.get("id")), x.get("title",""), self.company, None, x.get("absolute_url",""), ", ".join([loc.get("name","") for loc in x.get("locations",[])]) or "", "unknown", None, None, None, None, None, None, x.get("content",""), [], None) for x in data.get("jobs",[]) if x.get("absolute_url")]
