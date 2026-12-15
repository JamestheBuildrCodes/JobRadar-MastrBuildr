"""The React app reads specific fields from specific endpoints. If one of these changes, a page breaks silently, so they are pinned here."""
from .conftest import make_docx
from .helpers import discover, fill_profile

def has(d, *keys):
    missing = [k for k in keys if k not in d]
    assert not missing, f"missing {missing} in {sorted(d)}"

def test_every_frontend_call_returns_the_fields_pages_read(client, ada, fake_network):
    fill_profile(client, ada)
    sid, (jid,) = discover(client, ada, fake_network)
    cv = client.post("/api/cvs", headers=ada, files={"file": ("a.docx", make_docx(["Ada Lovelace", "ada@example.com", "Python, Docker"]), "application/octet-stream")}, data={"title": "CV", "category": "software_development"}).json()
    app = client.post("/api/applications", headers=ada, json={"job_id": jid}).json()
    client.post(f"/api/applications/{app['id']}/prepare", headers=ada)
    client.post(f"/api/applications/{app['id']}/submit-for-approval", headers=ada)
    client.post("/api/automation/rules", headers=ada, json={"name": "r"})
    g = lambda p: client.get("/api" + p, headers=ada)

    o = g("/analytics/overview?days=30").json()
    has(o, "kpis", "rates", "jobs_over_time", "jobs_by_source", "jobs_by_category", "match_distribution", "applications_by_status", "top_skills", "upcoming", "recent_activity", "source_health")
    has(o["kpis"], "jobs_discovered", "new_today", "relevant_matches", "high_priority", "saved", "applications_in_progress", "applications_submitted", "interviews", "offers")
    has(o["rates"]["response_rate"], "available", "value"); has(o["jobs_over_time"][0], "date", "jobs"); has(o["jobs_by_source"][0], "source_id", "name", "jobs", "relevant")
    has(o["source_health"][0], "source_id", "name", "status", "last_success_at"); has(o["top_skills"][0], "skill", "jobs", "you_have_it")

    jobs = g("/jobs?limit=20&offset=0&sort=newest&min_score=50").json(); has(jobs, "total", "items")
    has(jobs["items"][0], "id", "title", "company", "location", "work_mode", "employment_type", "category", "first_seen_at", "saved", "match", "sources", "salary_min", "salary_currency", "salary_period")
    d = g(f"/jobs/{jid}").json(); has(d, "skills", "requirements", "responsibilities", "description", "sources", "extraction_method", "application_url", "note")
    assert isinstance(g(f"/jobs/{jid}/similar").json(), list)

    m = g("/matches?limit=50").json()["items"][0]; has(m, "job", "match")
    has(m["match"], "score", "category", "breakdown", "matched_skills", "missing_skills", "concerns", "explanation", "suggested_resume", "next_action", "method_note")
    for dim in m["match"]["breakdown"].values(): has(dim, "score", "weight")

    s = g("/sources").json()[0]; has(s, "id", "kind", "name", "location", "status", "last_success_at", "next_scan_at", "scan_interval_minutes", "jobs_found", "last_error")
    has(g(f"/sources/{sid}/runs").json()[0], "id", "status", "started_at", "items_seen", "jobs_created", "error")

    p = g("/profile").json(); has(p, "headline", "summary", "location", "years_experience", "seniority", "remote_preference", "desired_roles", "preferred_locations", "employment_types", "salary_min", "salary_currency", "skills", "experiences", "education", "certifications", "projects", "links", "updated_at")
    for path in ("experiences", "education", "skills", "certifications", "projects", "links"): assert isinstance(g(f"/profile/{path}").json(), list)
    c = g("/cvs").json()[0]; has(c, "id", "title", "category", "is_default", "current_version"); has(c["current_version"], "version_no", "filename", "size_bytes", "uploaded_at", "parse_status")
    v = g(f"/cvs/{cv['id']}/versions/1").json(); has(v, "parsed", "parse_status", "parse_error"); has(v["parsed"], "name", "email", "phone", "summary", "skills", "links", "warnings")

    a = g(f"/applications/{app['id']}").json(); has(a, "status", "position", "company", "prepared_by", "cover_letter", "application_email", "application_url", "follow_up_on", "notes", "events", "answers", "missing_info", "pending_approval_id", "updated_at", "submitted_at")
    has(a["events"][0], "at", "kind", "to_status", "message"); has(a["answers"][0], "id", "question", "answer", "source")
    has(g("/applications?limit=100").json(), "total", "items")
    ap = g("/approvals").json()[0]; has(ap, "id", "package", "destination"); has(ap["package"], "position", "company", "match", "resume", "cover_letter", "answers")
    has(g("/automation/capabilities").json(), "note", "submission_integrations")
    has(g("/automation/rules").json()[0], "id", "name", "enabled", "config"); has(g("/automation/rules").json()[0]["config"], "auto_scan", "auto_match", "auto_notify", "auto_prepare", "min_score_prepare", "keywords", "excluded_keywords", "remote_only")
    assert isinstance(g("/automation/history").json(), list)
    has(g("/notifications/preferences").json(), "channels", "frequency", "min_score", "remote_only", "quiet_start", "quiet_end", "telegram_chat_id")
    n = g("/notifications?limit=50").json()[0]; has(n, "id", "title", "body", "read", "created_at"); has(g("/notifications/unread-count").json(), "count")
    has(g("/settings").json(), "timezone", "currency", "country"); sub = g("/settings/subscription").json(); has(sub, "plan", "usage", "period"); has(sub["usage"]["sources"], "used", "limit")
    me = g("/users/me").json(); has(me, "id", "email", "full_name", "email_verified")
