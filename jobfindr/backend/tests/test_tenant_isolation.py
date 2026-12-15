"""Every user-owned resource must be invisible and immutable to other users, enforced by the API, not the UI."""
import pytest
from .conftest import make_docx
from .helpers import discover, fill_profile

def seed(client, h, pages):
    fill_profile(client, h)
    sid, (jid,) = discover(client, h, pages)
    cv = client.post("/api/cvs", headers=h, files={"file": ("a.docx", make_docx(["Ada", "Python developer"]), "application/octet-stream")}, data={"title": "CV"}).json()["id"]
    app = client.post("/api/applications", headers=h, json={"job_id": jid}).json()["id"]
    client.post(f"/api/applications/{app}/prepare", headers=h)
    appr = client.post(f"/api/applications/{app}/submit-for-approval", headers=h).json()["approval_id"]
    rule = client.post("/api/automation/rules", headers=h, json={"name": "r"}).json()["id"]
    exp = client.post("/api/profile/experiences", headers=h, json={"company": "X", "title": "Dev"}).json()["id"]
    skill = client.get("/api/profile/skills", headers=h).json()[0]["id"]
    notif = client.get("/api/notifications", headers=h).json()[0]["id"]
    ans = client.get(f"/api/applications/{app}", headers=h).json()["answers"][0]["id"]
    return dict(sid=sid, jid=jid, cv=cv, app=app, appr=appr, rule=rule, exp=exp, skill=skill, notif=notif, ans=ans)

def test_other_users_get_404_on_every_resource(client, ada, bob, fake_network):
    ids = seed(client, ada, fake_network)
    I = ids
    probes = [("GET", f"/api/sources/{I['sid']}", None), ("PATCH", f"/api/sources/{I['sid']}", {"name": "hacked name"}), ("POST", f"/api/sources/{I['sid']}/scan", None),
              ("POST", f"/api/sources/{I['sid']}/pause", None), ("POST", f"/api/sources/{I['sid']}/resume", None), ("GET", f"/api/sources/{I['sid']}/runs", None),
              ("GET", f"/api/sources/{I['sid']}/jobs", None), ("DELETE", f"/api/sources/{I['sid']}", None),
              ("GET", f"/api/cvs/{I['cv']}", None), ("PATCH", f"/api/cvs/{I['cv']}", {"title": "hacked"}), ("GET", f"/api/cvs/{I['cv']}/versions/1", None),
              ("GET", f"/api/cvs/{I['cv']}/versions/1/download", None), ("POST", f"/api/cvs/{I['cv']}/versions/1/import", None), ("DELETE", f"/api/cvs/{I['cv']}", None),
              ("GET", f"/api/applications/{I['app']}", None), ("PATCH", f"/api/applications/{I['app']}", {"notes": "hacked"}), ("POST", f"/api/applications/{I['app']}/status", {"status": "interview"}),
              ("POST", f"/api/applications/{I['app']}/prepare", None), ("POST", f"/api/applications/{I['app']}/submit-for-approval", None),
              ("POST", f"/api/applications/{I['app']}/confirm-submitted", {"confirm": True}), ("POST", f"/api/applications/{I['app']}/answers", {"question": "q"}),
              ("PUT", f"/api/applications/{I['app']}/answers/{I['ans']}", {"question": "q", "answer": "hacked"}), ("DELETE", f"/api/applications/{I['app']}", None),
              ("GET", f"/api/approvals/{I['appr']}", None), ("POST", f"/api/approvals/{I['appr']}/approve", {}), ("POST", f"/api/approvals/{I['appr']}/reject", {}),
              ("PATCH", f"/api/approvals/{I['appr']}", {"cover_letter": "hacked"}), ("PATCH", f"/api/automation/rules/{I['rule']}", {"name": "hacked"}),
              ("DELETE", f"/api/automation/rules/{I['rule']}", None), ("PATCH", f"/api/profile/experiences/{I['exp']}", {"company": "x", "title": "y"}),
              ("DELETE", f"/api/profile/experiences/{I['exp']}", None), ("DELETE", f"/api/profile/skills/{I['skill']}", None), ("POST", f"/api/notifications/{I['notif']}/read", None),
              ("GET", f"/api/jobs/{I['jid']}", None), ("POST", f"/api/jobs/{I['jid']}/save", None), ("DELETE", f"/api/jobs/{I['jid']}/save", None), ("POST", f"/api/jobs/{I['jid']}/dismiss", None),
              ("GET", f"/api/jobs/{I['jid']}/similar", None), ("GET", f"/api/matches/{I['jid']}", None)]
    for method, path, body in probes:
        r = client.request(method, path, headers=bob, json=body)
        assert r.status_code == 404, f"{method} {path} -> {r.status_code} {r.text[:150]}"
    # nothing changed for the owner
    assert client.get(f"/api/applications/{ids['app']}", headers=ada).json()["status"] == "awaiting_approval"
    assert client.get(f"/api/sources/{ids['sid']}", headers=ada).json()["status"] == "active"

def test_lists_never_leak(client, ada, bob, fake_network):
    seed(client, ada, fake_network)
    for path in ("/api/sources", "/api/cvs", "/api/applications", "/api/approvals", "/api/automation/rules", "/api/notifications", "/api/profile/experiences", "/api/profile/skills", "/api/jobs", "/api/matches"):
        body = client.get(path, headers=bob).json()
        assert (body == [] or body.get("items") == [] or body.get("total") == 0), path
    prof = client.get("/api/profile", headers=bob).json()
    assert prof["headline"] == "" and prof["skills"] == [] and prof["experiences"] == []
    k = client.get("/api/analytics/overview", headers=bob).json()["kpis"]
    assert k["jobs_discovered"] == 0 and k["applications_submitted"] == 0

def test_cannot_attach_someone_elses_cv_or_job(client, ada, bob, fake_network):
    ids = seed(client, ada, fake_network)
    assert client.post("/api/applications", headers=bob, json={"company": "A", "position": "B", "resume_id": ids["cv"]}).status_code == 404
    assert client.post("/api/applications", headers=bob, json={"job_id": ids["jid"]}).status_code == 404
    mine = client.post("/api/applications", headers=bob, json={"company": "A", "position": "B"}).json()["id"]
    assert client.patch(f"/api/applications/{mine}", headers=bob, json={"resume_id": ids["cv"]}).status_code == 404

def test_deleting_one_account_leaves_others_intact(client, ada, bob, fake_network):
    seed(client, ada, fake_network); seed(client, bob, fake_network)
    assert client.request("DELETE", "/api/users/me", headers=ada, json={"password": "correct horse battery"}).status_code == 204
    assert client.get("/api/applications", headers=bob).json()["total"] == 1
    assert client.get("/api/jobs", headers=bob).json()["total"] == 1   # shared global job survives
    assert len(client.get("/api/cvs", headers=bob).json()) == 1
