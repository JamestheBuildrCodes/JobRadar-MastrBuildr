from sqlalchemy import select
from app.models import Application, ApprovalRequest
from .helpers import discover, fill_profile

def setup_job(client, h, pages):
    fill_profile(client, h, linkedin=None) if False else fill_profile(client, h)
    return discover(client, h, pages)[1][0]

def test_full_approval_first_flow(client, ada, fake_network):
    jid = setup_job(client, ada, fake_network)
    a = client.post("/api/applications", headers=ada, json={"job_id": jid}).json()
    assert a["status"] == "interested" and a["company"] == "Acme"
    assert client.post("/api/applications", headers=ada, json={"job_id": jid}).status_code == 409
    p = client.post(f"/api/applications/{a['id']}/prepare", headers=ada).json()
    assert p["origin"] == "template" and "Dear Hiring Team at Acme" in p["application"]["cover_letter"]
    assert "Ada Lovelace" in p["application"]["cover_letter"] and "python" in p["application"]["cover_letter"].lower()
    detail = client.get(f"/api/applications/{a['id']}", headers=ada).json()
    unanswered = [x for x in detail["answers"] if x["source"] == "needs_input"]
    assert unanswered and all(x["answer"] == "" for x in unanswered)             # never guessed
    assert next(x for x in detail["answers"] if "years of experience" in x["question"])["answer"] == "6 years"
    # cannot skip the gates
    assert client.post(f"/api/applications/{a['id']}/status", headers=ada, json={"status": "submitted"}).json()["error"]["code"] == "confirmation_required"
    assert client.post(f"/api/applications/{a['id']}/status", headers=ada, json={"status": "awaiting_approval"}).status_code == 409
    req = client.post(f"/api/applications/{a['id']}/submit-for-approval", headers=ada).json()
    assert req["status"] == "pending" and req["package"]["destination"].startswith("https://acme.test")
    assert client.get("/api/approvals", headers=ada).json()[0]["id"] == req["approval_id"]
    assert client.post(f"/api/applications/{a['id']}/confirm-submitted", headers=ada, json={"confirm": True}).json()["error"]["code"] == "approval_pending"
    edited = client.patch(f"/api/approvals/{req['approval_id']}", headers=ada, json={"cover_letter": "My own words."}).json()
    assert edited["package"]["cover_letter"] == "My own words."
    ok = client.post(f"/api/approvals/{req['approval_id']}/approve", headers=ada, json={}).json()
    assert ok["status"] == "approved" and "does not submit" in ok["notice"]
    cur = client.get(f"/api/applications/{a['id']}", headers=ada).json()
    assert cur["status"] == "ready_to_submit" and cur["submitted_at"] is None
    assert client.post(f"/api/approvals/{req['approval_id']}/approve", headers=ada, json={}).status_code == 409
    assert client.post(f"/api/applications/{a['id']}/confirm-submitted", headers=ada, json={"confirm": False}).status_code == 422
    done = client.post(f"/api/applications/{a['id']}/confirm-submitted", headers=ada, json={"confirm": True, "method": "company website"}).json()
    assert done["status"] == "submitted" and done["submitted_at"]
    kinds = [e["kind"] for e in client.get(f"/api/applications/{a['id']}", headers=ada).json()["events"]]
    assert kinds[0] == "created" and "approval_approved" in kinds and kinds[-1] == "submitted_confirmed"
    client.post(f"/api/applications/{a['id']}/status", headers=ada, json={"status": "interview"})
    assert client.get("/api/analytics/overview", headers=ada).json()["rates"]["interview_rate"]["value"] == 1.0

def test_reject_returns_to_preparing_and_user_edits_survive_prepare(client, ada, fake_network):
    jid = setup_job(client, ada, fake_network)
    a = client.post("/api/applications", headers=ada, json={"job_id": jid}).json()
    client.post(f"/api/applications/{a['id']}/prepare", headers=ada)
    client.patch(f"/api/applications/{a['id']}", headers=ada, json={"cover_letter": "Handwritten letter"})
    client.post(f"/api/applications/{a['id']}/prepare", headers=ada)
    assert client.get(f"/api/applications/{a['id']}", headers=ada).json()["cover_letter"] == "Handwritten letter"
    rid = client.post(f"/api/applications/{a['id']}/submit-for-approval", headers=ada).json()["approval_id"]
    client.post(f"/api/approvals/{rid}/reject", headers=ada, json={"note": "needs work"})
    assert client.get(f"/api/applications/{a['id']}", headers=ada).json()["status"] == "preparing"

def test_manual_application_and_validation(client, ada):
    assert client.post("/api/applications", headers=ada, json={"company": "X"}).status_code == 422
    assert client.post("/api/applications", headers=ada, json={"company": "X", "position": "Y", "status": "submitted"}).status_code == 422
    a = client.post("/api/applications", headers=ada, json={"company": "Zed", "position": "Writer", "follow_up_on": "2027-01-10", "notes": "met at event"}).json()
    assert client.patch(f"/api/applications/{a['id']}", headers=ada, json={"interview_details": {"when": "2027-01-05", "where": "Zoom"}}).json()["interview_details"]["where"] == "Zoom"
    assert client.get("/api/applications?q=writer", headers=ada).json()["total"] == 1
    assert client.post(f"/api/applications/{a['id']}/submit-for-approval", headers=ada).json()["error"]["code"] == "nothing_to_approve"
    assert client.delete(f"/api/applications/{a['id']}", headers=ada).status_code == 204

def test_automation_prepares_for_approval_but_never_submits(client, ada, fake_network):
    fill_profile(client, ada)
    assert client.post("/api/automation/rules", headers=ada, json={"name": "x", "config": {"submission_enabled": True}}).status_code == 422
    r = client.post("/api/automation/rules", headers=ada, json={"name": "Auto", "config": {"auto_prepare": True, "min_score_prepare": 50, "keywords": ["python"]}})
    assert r.status_code == 201
    discover(client, ada, fake_network)
    apps = client.get("/api/applications", headers=ada).json()["items"]
    assert len(apps) == 1 and apps[0]["status"] == "awaiting_approval" and apps[0]["prepared_by"] == "automation" and apps[0]["submitted_at"] is None
    assert client.get("/api/approvals", headers=ada).json()[0]["package"]["cover_letter"]
    assert client.post(f"/api/applications/{apps[0]['id']}/status", headers=ada, json={"status": "ready_to_submit"}).json()["error"]["code"] == "approval_required"
    assert any(n["kind"] == "approval_needed" for n in client.get("/api/notifications", headers=ada).json())
    assert client.get("/api/automation/capabilities", headers=ada).json()["submission_integrations"] == []

def test_excluded_keywords_stop_automation(client, ada, fake_network):
    fill_profile(client, ada)
    client.post("/api/automation/rules", headers=ada, json={"name": "Auto", "config": {"auto_prepare": True, "min_score_prepare": 10, "excluded_keywords": ["docker"]}})
    discover(client, ada, fake_network)
    assert client.get("/api/applications", headers=ada).json()["total"] == 0
