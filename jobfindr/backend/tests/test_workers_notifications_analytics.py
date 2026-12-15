from datetime import datetime, timedelta, timezone
import pytest
from kombu.exceptions import OperationalError
from sqlalchemy import select
from app.mailer import MemoryMailer
from app.models import JobSource, Notification, SourceItem, SourceScanRun
from app.services import notifications as notif
from app.workers import tasks
from .conftest import RSS, rss_item
from .helpers import FEED, discover, fill_profile

def test_dispatcher_scans_only_due_active_sources(client, ada, fake_network, db):
    fake_network[FEED] = RSS % rss_item("Senior Python Developer at Acme", "https://acme.test/j/1", "We are hiring a Python developer. Requirements: 5 years of experience. Apply now. Full-time remote.")
    due = client.post("/api/sources", headers=ada, json={"kind": "rss", "name": "Due", "location": FEED}).json()["id"]
    fake_network["https://later.example.test/x"] = fake_network[FEED]
    later = client.post("/api/sources", headers=ada, json={"kind": "rss", "name": "Later", "location": "https://later.example.test/x"}).json()["id"]
    paused = client.post("/api/sources", headers=ada, json={"kind": "rss", "name": "Paused", "location": "https://paused.example.test/x"}).json()["id"]
    client.post(f"/api/sources/{paused}/pause", headers=ada)
    db.get(JobSource, later).next_scan_at = datetime.now(timezone.utc) + timedelta(hours=2); db.commit()
    assert tasks.dispatch_due_scans() == 1
    assert client.get(f"/api/sources/{due}/runs", headers=ada).json()[0]["status"] == "succeeded"
    assert client.get(f"/api/sources/{later}/runs", headers=ada).json() == [] and client.get(f"/api/sources/{paused}/runs", headers=ada).json() == []
    assert tasks.dispatch_due_scans() == 0   # next_scan_at moved forward: no double scanning

def test_dispatcher_respects_auto_scan_off_and_recovers_stale_runs(client, ada, fake_network, db):
    fake_network[FEED] = RSS % rss_item("A Role at B", "https://b.test/1", "We are hiring. Requirements: x years of experience. Apply now.")
    sid = client.post("/api/sources", headers=ada, json={"kind": "rss", "name": "Src", "location": FEED}).json()["id"]
    client.post("/api/automation/rules", headers=ada, json={"name": "off", "config": {"auto_scan": False}})
    assert tasks.dispatch_due_scans() == 0
    db.add(SourceScanRun(source_id=sid, user_id=db.get(JobSource, sid).user_id, status="running", started_at=datetime.now(timezone.utc) - timedelta(hours=1))); db.commit()
    tasks.dispatch_due_scans()
    assert client.get(f"/api/sources/{sid}/runs", headers=ada).json()[0]["status"] == "failed"

def test_queue_outage_returns_503_and_marks_run_failed(client, ada, fake_network, monkeypatch):
    sid = client.post("/api/sources", headers=ada, json={"kind": "rss", "name": "Src", "location": FEED}).json()["id"]
    monkeypatch.setattr(tasks.scan_source, "apply_async", lambda *a, **k: (_ for _ in ()).throw(OperationalError("redis down")))
    r = client.post(f"/api/sources/{sid}/scan", headers=ada)
    assert r.status_code == 503 and r.json()["error"]["code"] == "queue_unavailable"
    assert client.get(f"/api/sources/{sid}/runs", headers=ada).json()[0]["status"] == "failed"

def test_concurrent_scan_is_rejected(client, ada, fake_network, db):
    sid = client.post("/api/sources", headers=ada, json={"kind": "rss", "name": "Src", "location": FEED}).json()["id"]
    s = db.get(JobSource, sid)
    db.add(SourceScanRun(source_id=sid, user_id=s.user_id, status="running", started_at=datetime.now(timezone.utc))); db.commit()
    assert client.post(f"/api/sources/{sid}/scan", headers=ada).json()["error"]["code"] == "scan_in_progress"

def test_transient_error_is_recorded_and_not_reported_as_queue_outage(client, ada, fake_network):
    """Eager mode cannot re-run retries; the real retry/backoff path is verified against a live Celery worker (scripts/e2e_worker.py)."""
    from app import net
    fake_network[FEED] = net.FetchError("HTTP 503 from feed.example.test")
    sid = client.post("/api/sources", headers=ada, json={"kind": "rss", "name": "Src", "location": FEED}).json()["id"]
    assert client.post(f"/api/sources/{sid}/scan", headers=ada).status_code == 202
    runs = client.get(f"/api/sources/{sid}/runs", headers=ada).json()
    assert runs[0]["status"] == "failed" and "503" in runs[0]["error"]
    assert client.get(f"/api/sources/{sid}", headers=ada).json()["consecutive_failures"] == 1

def test_match_notification_dedupe_and_prefs(client, ada, fake_network):
    fill_profile(client, ada)
    sid, _ = discover(client, ada, fake_network)
    n = [x for x in client.get("/api/notifications", headers=ada).json() if x["kind"] == "job_match"]
    assert len(n) == 1 and "match" in n[0]["title"]
    client.post("/api/matches/recompute", headers=ada); client.post("/api/matches/recompute", headers=ada)
    assert len([x for x in client.get("/api/notifications", headers=ada).json() if x["kind"] == "job_match"]) == 1   # no repeats
    assert client.get("/api/notifications/unread-count", headers=ada).json()["count"] >= 1
    client.post(f"/api/notifications/{n[0]['id']}/read", headers=ada); client.post("/api/notifications/read-all", headers=ada)
    assert client.get("/api/notifications/unread-count", headers=ada).json()["count"] == 0

def test_threshold_and_remote_prefs_suppress_notifications(client, ada, fake_network):
    fill_profile(client, ada)
    assert client.put("/api/notifications/preferences", headers=ada, json={"min_score": 100}).json()["min_score"] == 100
    discover(client, ada, fake_network)
    assert [x for x in client.get("/api/notifications", headers=ada).json() if x["kind"] == "job_match"] == []

def test_quiet_hours_digest_and_grouped_email(client, ada, db):
    assert notif.in_quiet(23, 22, 7) and notif.in_quiet(3, 22, 7) and not notif.in_quiet(12, 22, 7) and not notif.in_quiet(5, None, None)
    client.put("/api/notifications/preferences", headers=ada, json={"channels": {"in_app": True, "email": True, "telegram": False}, "quiet_start": 22, "quiet_end": 7})
    client.patch("/api/settings", headers=ada, json={"timezone": "UTC"})
    uid = db.scalar(select(JobSource.user_id)) or db.execute(select(__import__("app.models", fromlist=["User"]).User.id)).scalar()
    night = datetime(2026, 12, 14, 23, 0, tzinfo=timezone.utc)
    for i in range(3): notif.notify(db, uid, "job_match", f"Job {i}", "Acme", "/jobs/x", f"k{i}", now=night)
    db.commit()
    ns = list(db.scalars(select(Notification)))
    assert all(n.deliver_after.replace(tzinfo=timezone.utc) == datetime(2026, 12, 15, 7, 0, tzinfo=timezone.utc) for n in ns)
    MemoryMailer.outbox.clear()
    assert notif.deliver_due(db, night + timedelta(hours=1)) == 0
    assert notif.deliver_due(db, night + timedelta(hours=9)) == 3
    db.commit()
    mails = [m for m in MemoryMailer.outbox if "update" in m["subject"]]
    assert len(mails) == 1 and "3 new update" in mails[0]["text"]       # a burst becomes one email
    assert notif.deliver_due(db, night + timedelta(hours=10)) == 0 and len([m for m in MemoryMailer.outbox if "update" in m["subject"]]) == 1

def test_channels_limited_by_plan(client, ada):
    r = client.put("/api/notifications/preferences", headers=ada, json={"channels": {"in_app": True, "email": False, "telegram": True}})
    assert r.status_code == 403 and r.json()["error"]["code"] == "plan_limit_reached"

def test_maintenance_task(client, ada, db):
    out = tasks.maintenance()
    assert set(out) == {"auth_tokens", "sessions", "raw_items_trimmed"}

def test_analytics_unavailable_is_not_zero(client, ada):
    d = client.get("/api/analytics/overview", headers=ada).json()
    assert d["kpis"]["jobs_discovered"] == 0
    for k in ("response_rate", "interview_rate", "offer_rate"):
        assert d["rates"][k] == {"available": False, "value": None, "numerator": 0, "denominator": 0}
    assert len(d["jobs_over_time"]) == 30 and d["top_skills"] == [] and d["upcoming"] == []

def test_analytics_from_real_records(client, ada, fake_network):
    fill_profile(client, ada)
    discover(client, ada, fake_network)
    jid = client.get("/api/jobs", headers=ada).json()["items"][0]["id"]
    client.post(f"/api/jobs/{jid}/save", headers=ada, json={"interested": True, "note": "great"})
    a = client.post("/api/applications", headers=ada, json={"job_id": jid, "follow_up_on": (datetime.now() + timedelta(days=3)).date().isoformat()}).json()
    client.post(f"/api/applications/{a['id']}/confirm-submitted", headers=ada, json={"confirm": True})
    d = client.get("/api/analytics/overview?days=7", headers=ada).json()
    assert d["kpis"]["jobs_discovered"] == 1 and d["kpis"]["saved"] == 1 and d["kpis"]["applications_submitted"] == 1 and d["kpis"]["relevant_matches"] == 1
    assert d["rates"]["response_rate"]["available"] and d["rates"]["response_rate"]["value"] == 0.0 and d["rates"]["response_rate"]["denominator"] == 1
    assert sum(x["jobs"] for x in d["jobs_over_time"]) == 1 and len(d["jobs_over_time"]) == 7
    assert d["jobs_by_source"][0]["jobs"] == 1 and d["jobs_by_category"][0]["category"] == "software_development"
    assert {s["skill"]: s["you_have_it"] for s in d["top_skills"]}["python"] is True
    assert d["upcoming"][0]["type"] == "follow_up" and d["applications_by_status"] == {"submitted": 1}
    assert client.get(f"/api/jobs/{jid}", headers=ada).json()["note"] == "great"

def test_dispatcher_skips_sources_with_a_scan_already_in_flight(client, ada, fake_network, db):
    fake_network[FEED] = RSS % rss_item("A Role at B", "https://b.test/1", "We are hiring. Requirements: x years of experience. Apply now.")
    sid = client.post("/api/sources", headers=ada, json={"kind": "rss", "name": "Src", "location": FEED}).json()["id"]
    s = db.get(JobSource, sid)
    db.add(SourceScanRun(source_id=sid, user_id=s.user_id, status="queued", started_at=datetime.now(timezone.utc))); db.commit()
    assert tasks.dispatch_due_scans() == 0
