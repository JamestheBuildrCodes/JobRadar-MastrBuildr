import calendar
from datetime import datetime, timezone
from urllib.parse import urljoin
import feedparser
from bs4 import BeautifulSoup
from .. import net
from ..services.textutil import html_to_text
from .base import Connector, RawItem, TransientError

def discover_feeds(html: str, base_url: str) -> list[str]:
    soup = BeautifulSoup(html, "lxml")
    out = []
    for link in soup.find_all("link", rel=lambda v: v and "alternate" in v):
        if (link.get("type") or "").lower() in ("application/rss+xml", "application/atom+xml") and link.get("href"):
            out.append(urljoin(base_url, link["href"]))
    return out

def parse_feed(body: bytes) -> list[RawItem]:
    parsed = feedparser.parse(body)
    if not parsed.entries:
        raise net.FetchError("The URL did not return a valid feed with entries.")
    items = []
    for e in parsed.entries[:200]:
        link = e.get("link", "")
        title = (e.get("title") or "").strip()
        if not (link or e.get("id")) or not title:
            continue
        content = " ".join(c.get("value", "") for c in e.get("content", [])) or e.get("summary", "")
        ts = e.get("published_parsed") or e.get("updated_parsed")
        published = datetime.fromtimestamp(calendar.timegm(ts), tz=timezone.utc) if ts else None
        items.append(RawItem(external_id=(e.get("id") or link)[:500], url=link, title=title,
                             text=html_to_text(content), published_at=published))
    return items

class RSSConnector(Connector):
    kind = "rss"
    def fetch(self, source):
        try:
            body, _, _ = net.safe_get(source.location, accept="application/rss+xml, application/atom+xml, application/xml, text/xml")
        except net.BlockedURL:
            raise
        except net.FetchError as e:
            if "HTTP 5" in str(e) or "resolve" in str(e):
                raise TransientError(str(e))
            raise
        return parse_feed(body)
