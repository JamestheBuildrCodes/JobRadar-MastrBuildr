import hashlib
import time
from datetime import datetime
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from .. import net
from ..config import settings
from ..services.textutil import html_to_text
from .base import Connector, RawItem, TransientError, jsonld_jobpostings

def _fetch_html(url: str) -> tuple[str, str]:
    if not net.robots_allowed(url):
        raise net.FetchError("Blocked by the site's robots.txt, so Job Findr will not scan it.")
    try:
        body, _, final = net.safe_get(url, accept="text/html,application/xhtml+xml")
    except net.BlockedURL:
        raise
    except net.FetchError as e:
        if "HTTP 5" in str(e):
            raise TransientError(str(e))
        raise
    return body.decode("utf-8", "ignore"), final

def _item_from_html(html: str, url: str) -> list[RawItem]:
    postings = jsonld_jobpostings(html)
    items = []
    for p in postings:
        purl = p.get("url") or url
        ext = str((p.get("identifier") or {}).get("value") if isinstance(p.get("identifier"), dict) else p.get("identifier") or purl)
        items.append(RawItem(external_id=ext[:500], url=purl, title=str(p.get("title", "")), text=html_to_text(p.get("description", "")), structured=p))
    if items:
        return items
    soup = BeautifulSoup(html, "lxml")
    title = (soup.find("meta", property="og:title") or {}).get("content") or (soup.title.string if soup.title and soup.title.string else "")
    body = html_to_text(str(soup.body or soup))
    # Do not turn an arbitrary homepage, blog post, or navigation page into a fake job.
    # Heuristic fallback is deliberately conservative when schema.org JobPosting is absent.
    title = title.strip()
    lowered = body.lower()
    signals = (
        "responsibilities", "requirements", "qualifications", "how to apply", "apply now",
        "job description", "employment type", "salary", "benefits", "experience required",
        "what you will do", "what we're looking for", "what we are looking for",
    )
    signal_count = sum(1 for signal in signals if signal in lowered)
    if not title or len(body) < 350 or signal_count < 2:
        return []
    return [RawItem(external_id=hashlib.sha1(url.encode()).hexdigest(), url=url, title=title, text=body[:20000])]

class WebsiteConnector(Connector):
    """Public pages only. Prefers schema.org JobPosting data; optional `link_selector` follows job links from a listing page.
    Respects robots.txt, never logs in, never solves CAPTCHAs, and throttles requests."""
    kind = "website"
    def fetch(self, source):
        html, final = _fetch_html(source.location)
        items = _item_from_html(html, final) if not (source.config or {}).get("link_selector") else []
        sel = (source.config or {}).get("link_selector")
        if sel:
            links = []
            for a in BeautifulSoup(html, "lxml").select(sel)[: int((source.config or {}).get("max_items", 20))]:
                if a.get("href"):
                    links.append(urljoin(final, a["href"]))
            for link in dict.fromkeys(links):
                time.sleep(settings.fetch_delay_seconds)
                try:
                    page, purl = _fetch_html(link)
                except net.FetchError:
                    continue
                items.extend(_item_from_html(page, purl)[:1])
        return items

class UrlListConnector(Connector):
    """User-submitted job links (stored in source.config['urls'])."""
    kind = "url"
    def fetch(self, source):
        items = []
        for url in (source.config or {}).get("urls", [])[:50]:
            try:
                page, purl = _fetch_html(url)
            except net.FetchError:
                continue
            items.extend(_item_from_html(page, purl)[:1])
            time.sleep(settings.fetch_delay_seconds)
        return items
