import json
from sqlalchemy import func, select
from app import net
from app.connectors import ConnectorUnavailable, TelegramConnector
from app.connectors.ats import ATSConnector
from app.models import Job, JobMatch, JobSource, SourceItem, SourceScanRun
from app.services import ingest
from app.services.dedupe import fingerprint, normalize_url
from app.services.extract import extract_candidate, looks_like_job, parse_salary, split_title
from app.connectors.base import RawItem
from .conftest import JOB_DESC, RSS, rss_item, signup

FEED = "https://feed.example.test/jobs.xml"

def add_source(client, h, url=FEED, name="Feed", kind="rss"):
    r = client.post("/api/sources", headers=h, json={"kind": kind, "name": name, "location": url})
    assert r.status_code == 201, r.text
    return r.json()["id"]

def scan(client, h, sid):
    r = client.post(f"/api/sources/{sid}/scan", headers=h)
    assert r.status_code == 202, r.text
    return client.get(f"/api/sources/{sid}/runs", headers=h).json()[0]

def test_extraction_unit():
    assert split_title("Senior Python Developer at Acme Corp") == ("Senior Python Developer", "Acme Corp")
    assert split_title("Acme Corp is hiring a Customer Support Agent")[0] == "Customer Support Agent"
    assert parse_salary("Pay $90,000 - $120,000 per year")[:2] == (90000, 120000)
    assert parse_salary("£18-24 per hour") == (18, 24, "GBP", "hour")
    assert looks_like_job("Developer at X", "We are hiring. Requirements: Python. Apply now.")
    assert not looks_like_job("Our summer sale", "Great discounts on shoes and bags this week only!")
    c = extract_candidate(RawItem("1", "https://acme.test/j/1", "Senior Python Developer at Acme", "We are hiring.\nRequirements\n- 5+ years of experience with Python\n- Docker\nFully remote. Full-time. Location: Remote, Germany\nSalary $90k - $120k"))
    assert c.company == "Acme" and c.work_mode == "remote" and c.seniority == "senior" and c.country == "Germany" and c.salary_min == 90000
    assert c.experience_min_years == 5 and {"python", "docker"} <= set(c.skills) and c.category == "software_development"

def test_rss_scan_creates_jobs_and_skips_non_jobs(client, ada, fake_network, db):
    fake_network[FEED] = RSS % (rss_item("Senior Python Developer at Acme", "https://acme.test/j/1?utm_source=feed", JOB_DESC) +
                                rss_item("Our company picnic photos", "https://acme.test/blog/picnic", "Photos from our summer picnic, with lots of smiling people and food."))
    sid = add_source(client, ada)
    run = scan(client, ada, sid)
    assert run["status"] == "succeeded" and run["items_seen"] == 2 and run["jobs_created"] == 1
    jobs = client.get("/api/jobs", headers=ada).json()
    assert jobs["total"] == 1
    j = jobs["items"][0]
    assert j["title"] == "Senior Python Developer" and j["company"] == "Acme" and j["work_mode"] == "remote" and j["salary_min"] == 90000
    assert j["sources"][0]["name"] == "Feed"
    detail = client.get(f"/api/jobs/{j['id']}", headers=ada).json()
    assert "python" in detail["skills"] and detail["requirements"]
    src = client.get(f"/api/sources/{sid}", headers=ada).json()
    assert src["jobs_found"] == 1 and src["last_success_at"] and src["next_scan_at"] and src["status"] == "active"

def test_rescan_is_idempotent(client, ada, fake_network, db):
    fake_network[FEED] = RSS % rss_item("Senior Python Developer at Acme", "https://acme.test/j/1", JOB_DESC)
    sid = add_source(client, ada)
    scan(client, ada, sid); r2 = scan(client, ada, sid)
    assert r2["items_new"] == 0 and r2["jobs_created"] == 0
    assert db.scalar(select(func.count()).select_from(Job)) == 1 and db.scalar(select(func.count()).select_from(SourceItem)) == 1

def test_duplicates_across_sources_and_users(client, ada, bob, fake_network, db):
    fake_network[FEED] = RSS % rss_item("Senior Python Developer at Acme", "https://acme.test/j/1", JOB_DESC)
    fake_network["https://other.example.test/rss"] = RSS % rss_item("Acme Inc: Sr Python Developer (Remote)", "https://boards.test/acme-python-77", JOB_DESC)
    a1 = add_source(client, ada); a2 = add_source(client, ada, "https://other.example.test/rss", "Other")
    b1 = add_source(client, bob)
    for h, s in ((ada, a1), (ada, a2), (bob, b1)): scan(client, h, s)
    assert db.scalar(select(func.count()).select_from(Job)) == 1  # one global job record
    assert db.scalar(select(func.count()).select_from(SourceItem)) == 3  # three sightings keep their provenance
    assert client.get("/api/jobs", headers=ada).json()["total"] == 1 and client.get("/api/jobs", headers=bob).json()["total"] == 1
    assert normalize_url("HTTPS://www.Acme.test/j/1/?utm_source=x&ref=y#top") == "https://acme.test/j/1"
    assert fingerprint("Acme Inc", "Senior Python Developer (Remote)", "", "remote") == fingerprint("ACME", "Python Developer Senior", "x", "remote")

def test_users_only_see_jobs_from_their_own_sources(client, ada, bob, fake_network):
    fake_network[FEED] = RSS % rss_item("Senior Python Developer at Acme", "https://acme.test/j/1", JOB_DESC)
    scan(client, ada, add_source(client, ada))
    job_id = client.get("/api/jobs", headers=ada).json()["items"][0]["id"]
    assert client.get("/api/jobs", headers=bob).json()["total"] == 0
    assert client.get(f"/api/jobs/{job_id}", headers=bob).status_code == 404
    assert client.post(f"/api/jobs/{job_id}/save", headers=bob).status_code == 404

def test_failing_source_backs_off_and_flags_error(client, ada, fake_network, db):
    fake_network[FEED] = net.FetchError("HTTP 404 from feed.example.test")
    sid = add_source(client, ada)
    run = scan(client, ada, sid)
    assert run["status"] == "failed" and "404" in run["error"]
    s = client.get(f"/api/sources/{sid}", headers=ada).json()
    assert s["consecutive_failures"] == 1 and s["last_error"]
    for _ in range(4): client.post(f"/api/sources/{sid}/scan", headers=ada)
    assert client.get(f"/api/sources/{sid}", headers=ada).json()["status"] == "error"
    fake_network[FEED] = RSS % rss_item("Senior Python Developer at Acme", "https://acme.test/j/1", JOB_DESC)
    client.post(f"/api/sources/{sid}/resume", headers=ada)
    assert scan(client, ada, sid)["status"] == "succeeded"
    assert client.get(f"/api/sources/{sid}", headers=ada).json()["status"] == "active"
    assert any(n["kind"] == "source_error" for n in client.get("/api/notifications", headers=ada).json())

def test_one_bad_item_does_not_sink_the_scan(client, ada, fake_network, monkeypatch):
    fake_network[FEED] = RSS % (rss_item("Senior Python Developer at Acme", "https://acme.test/j/1", JOB_DESC) +
                                rss_item("Customer Support Agent at Beta", "https://beta.test/j/2", "We are hiring a Customer Support Agent. Requirements: 2 years of experience with Zendesk. Apply now. Full-time."))
    orig = ingest.extract_candidate
    monkeypatch.setattr(ingest, "extract_candidate", lambda raw: (_ for _ in ()).throw(RuntimeError("boom")) if "Acme" in raw.title else orig(raw))
    run = scan(client, ada, add_source(client, ada))
    assert run["status"] == "succeeded" and run["jobs_created"] == 1

def test_paused_source_is_not_scanned_and_limits(client, ada, fake_network):
    sid = add_source(client, ada)
    client.post(f"/api/sources/{sid}/pause", headers=ada)
    assert client.post(f"/api/sources/{sid}/scan", headers=ada).status_code == 409
    assert client.post("/api/sources", headers=ada, json={"kind": "rss", "name": "Feed", "location": FEED}).status_code == 409  # duplicate source
    for i in range(4): add_source(client, ada, f"https://f{i}.example.test/x.xml", f"F{i}")
    r = client.post("/api/sources", headers=ada, json={"kind": "rss", "name": "Sixth", "location": "https://six.example.test/x.xml"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "plan_limit_reached"

def test_source_validation_rules(client, ada):
    bad = lambda **b: client.post("/api/sources", headers=ada, json=b).status_code
    assert bad(kind="rss", name="x", location="https://a.example.test/f") == 422          # name too short
    assert bad(kind="rss", name="Feed", location="ftp://a.example.test/f") == 422
    assert bad(kind="telegram", name="TG", location="not a handle!") == 422
    assert bad(kind="ats", name="GH", location="acme", config={}) == 422
    r = client.post("/api/sources", headers=ada, json={"kind": "telegram", "name": "TG", "location": "@remote_jobs_ng"})
    assert r.status_code == 201 and r.json()["ingestion_available"] is False

def test_telegram_unavailable_without_credentials_and_fake_client_works(client, ada, db):
    sid = client.post("/api/sources", headers=ada, json={"kind": "telegram", "name": "TG", "location": "@remote_jobs_ng"}).json()["id"]
    run = scan(client, ada, sid)
    assert run["status"] == "failed" and "not configured" in run["error"]
    assert client.get(f"/api/sources/{sid}", headers=ada).json()["status"] == "error"
    from types import SimpleNamespace
    from datetime import datetime, timezone
    class Fake:
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def iter_messages(self, handle, limit, min_id):
            for i, t in ((7, "🚀 Hiring: Customer Support Agent at Beta\nRequirements\n- 2 years of experience with Zendesk\nFull-time, remote. Apply now"), (6, "good morning everyone")):
                yield SimpleNamespace(id=i, message=t, date=datetime.now(timezone.utc))
    src = db.get(JobSource, sid)
    items = TelegramConnector(client_factory=Fake).fetch(src)
    assert len(items) == 2 and src.config["last_message_id"] == 7

def test_greenhouse_and_lever_parsing():
    gh = {"jobs": [{"id": 1, "title": "Support Agent", "absolute_url": "https://boards.greenhouse.io/x/jobs/1", "location": {"name": "Remote"}, "updated_at": "2026-12-01T10:00:00Z",
                    "content": "&lt;p&gt;We are hiring. Requirements: &lt;ul&gt;&lt;li&gt;Zendesk&lt;/li&gt;&lt;/ul&gt;&lt;/p&gt;"}]}
    it = ATSConnector._greenhouse(gh)[0]
    assert it.external_id == "gh-1" and "Zendesk" in it.text and "<" not in it.text
    lv = ATSConnector._lever([{"id": "abc", "text": "Writer", "hostedUrl": "https://jobs.lever.co/x/abc", "createdAt": 1764000000000, "workplaceType": "remote",
                               "descriptionPlain": "We are hiring a writer.", "categories": {"location": "Lagos", "commitment": "Full-time"}, "lists": []}])[0]
    assert lv.structured["work_mode"] == "remote" and lv.title == "Writer"

def test_website_jsonld_and_robots(client, ada, fake_network):
    page = "https://careers.example.test/"
    ld = {"@context": "https://schema.org", "@type": "JobPosting", "title": "Virtual Assistant", "description": "<p>We are hiring a virtual assistant. Requirements: scheduling and email. Apply now.</p>",
          "hiringOrganization": {"@type": "Organization", "name": "Brightdesk"}, "employmentType": "PART_TIME", "jobLocationType": "TELECOMMUTE",
          "validThrough": "2027-01-31", "url": "https://careers.example.test/va", "baseSalary": {"@type": "MonetaryAmount", "currency": "USD", "value": {"minValue": 18, "maxValue": 24, "unitText": "HOUR"}}}
    fake_network[page] = f'<html><head><script type="application/ld+json">{json.dumps(ld)}</script></head><body>hi</body></html>'
    sid = client.post("/api/sources", headers=ada, json={"kind": "website", "name": "Careers", "location": page}).json()["id"]
    assert scan(client, ada, sid)["jobs_created"] == 1
    j = client.get("/api/jobs", headers=ada).json()["items"][0]
    assert j["company"] == "Brightdesk" and j["work_mode"] == "remote" and j["salary_period"] == "hour" and j["deadline"] == "2027-01-31" and j["employment_type"] == "part_time"
    fake_network["__robots_block__"] = True
    run = scan(client, ada, sid)
    assert run["status"] == "failed" and "robots.txt" in run["error"]

def test_submit_url_creates_one_on_demand_source(client, ada, fake_network):
    url = "https://careers.example.test/job/9"
    fake_network[url] = "<html><head><title>Customer Support Agent at Beta</title></head><body>We are hiring a Customer Support Agent. Requirements: 2 years of experience with Zendesk and CRM. Apply now. Full-time remote. " + "More detail. " * 12 + "</body></html>"
    assert client.post("/api/jobs/submit-url", headers=ada, json={"url": url}).status_code == 202
    assert client.post("/api/jobs/submit-url", headers=ada, json={"url": url}).status_code == 202
    assert len(client.get("/api/sources", headers=ada).json()) == 1
    assert client.get("/api/jobs", headers=ada).json()["total"] == 1

def test_feed_validate_and_discovery(client, ada, fake_network):
    fake_network[FEED] = RSS % rss_item("A Role at B", "https://b.test/1", "We are hiring a role. Requirements: x. Apply now.")
    assert client.post("/api/sources/validate", headers=ada, json={"url": FEED}).json()["type"] == "feed"
    fake_network["https://site.example.test/"] = '<html><head><link rel="alternate" type="application/rss+xml" href="/jobs.rss"></head></html>'
    r = client.post("/api/sources/validate", headers=ada, json={"url": "https://site.example.test/"}).json()
    assert r["feeds"] == ["https://site.example.test/jobs.rss"]


def test_website_fallback_rejects_non_job_pages():
    from app.connectors.website import _item_from_html
    html = "<html><head><title>Welcome to Example</title></head><body><p>We share news and updates about our company.</p></body></html>"
    assert _item_from_html(html, "https://example.com/") == []

def test_website_fallback_accepts_job_detail_page():
    from app.connectors.website import _item_from_html
    html = "<html><head><title>Python Developer</title></head><body>" + ("Responsibilities include building APIs. Requirements include Python experience. " * 8) + "</body></html>"
    items = _item_from_html(html, "https://example.com/jobs/python")
    assert len(items) == 1 and items[0].title == "Python Developer"
