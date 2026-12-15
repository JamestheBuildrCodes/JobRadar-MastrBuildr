import re
from sqlalchemy import select
from app.mailer import MemoryMailer
from app.models import AuditLog, Plan, User
from .conftest import signup

def test_register_login_me(client):
    h = signup(client)
    me = client.get("/api/users/me", headers=h).json()
    assert me["email"] == "ada@example.com" and me["email_verified"] is False
    r = client.post("/api/auth/login", json={"email": "ADA@example.com", "password": "correct horse battery"})
    assert r.status_code == 200 and r.json()["access_token"]
    assert any("Verify" in m["subject"] for m in MemoryMailer.outbox)

def test_duplicate_weak_and_bad_login(client):
    signup(client)
    assert client.post("/api/auth/register", json={"email": "ada@example.com", "password": "another good password"}).status_code == 409
    assert client.post("/api/auth/register", json={"email": "x@example.com", "password": "short"}).json()["error"]["code"] == "weak_password"
    r = client.post("/api/auth/login", json={"email": "ada@example.com", "password": "wrong password!"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "invalid_credentials"
    assert client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong password!"}).json()["error"]["message"] == r.json()["error"]["message"]

def test_unauthenticated_and_tampered_token(client, ada):
    assert client.get("/api/users/me").status_code == 401
    assert client.get("/api/users/me", headers={"Authorization": ada["Authorization"][:-3] + "abc"}).status_code == 401
    assert client.get("/api/jobs").status_code == 401

def test_refresh_rotation_and_reuse_detection(client):
    r = client.post("/api/auth/register", json={"email": "r@example.com", "password": "correct horse battery"}).json()
    old = r["refresh_token"]
    new = client.post("/api/auth/refresh", json={"refresh_token": old}).json()
    assert new["refresh_token"] != old
    assert client.post("/api/auth/refresh", json={"refresh_token": old}).status_code == 401      # reuse of a rotated token
    assert client.post("/api/auth/refresh", json={"refresh_token": new["refresh_token"]}).status_code == 401  # whole family revoked

def test_logout_revokes_access_token(client):
    r = client.post("/api/auth/register", json={"email": "l@example.com", "password": "correct horse battery"}).json()
    h = {"Authorization": "Bearer " + r["access_token"]}
    assert client.get("/api/users/me", headers=h).status_code == 200
    assert client.post("/api/auth/logout", json={"refresh_token": r["refresh_token"]}).status_code == 204
    assert client.get("/api/users/me", headers=h).status_code == 401

def test_email_verification(client, ada, db):
    token = re.search(r"token=([\w-]+)", MemoryMailer.outbox[-1]["text"]).group(1)
    assert client.post("/api/auth/verify-email", json={"token": token}).status_code == 200
    assert client.get("/api/users/me", headers=ada).json()["email_verified"] is True
    assert client.post("/api/auth/verify-email", json={"token": token}).status_code == 400  # single use

def test_password_reset_flow_and_no_enumeration(client):
    h = signup(client)
    assert client.post("/api/auth/request-password-reset", json={"email": "ghost@example.com"}).status_code == 202
    assert len(MemoryMailer.outbox) == 1  # nothing sent for unknown address (only the verification mail exists)
    client.post("/api/auth/request-password-reset", json={"email": "ada@example.com"})
    token = re.search(r"token=([\w-]+)", MemoryMailer.outbox[-1]["text"]).group(1)
    assert client.post("/api/auth/reset-password", json={"token": token, "new_password": "a brand new passphrase"}).status_code == 200
    assert client.get("/api/users/me", headers=h).status_code == 401  # old sessions ended
    assert client.post("/api/auth/login", json={"email": "ada@example.com", "password": "a brand new passphrase"}).status_code == 200
    assert client.post("/api/auth/reset-password", json={"token": token, "new_password": "yet another passphrase"}).status_code == 400

def test_change_password_and_audit(client, ada, db):
    assert client.post("/api/users/me/password", headers=ada, json={"current_password": "nope nope nope", "new_password": "a brand new passphrase"}).status_code == 403
    assert client.post("/api/users/me/password", headers=ada, json={"current_password": "correct horse battery", "new_password": "a brand new passphrase"}).status_code == 204
    actions = {a.action for a in db.scalars(select(AuditLog))}
    assert {"auth.register", "auth.password_changed"} <= actions

def test_account_deletion_removes_everything(client, ada, db):
    client.post("/api/profile/skills", headers=ada, json={"name": "Python"})
    assert client.request("DELETE", "/api/users/me", headers=ada, json={"password": "wrong wrong wrong"}).status_code == 403
    assert client.request("DELETE", "/api/users/me", headers=ada, json={"password": "correct horse battery"}).status_code == 204
    assert db.scalar(select(User).where(User.email == "ada@example.com")) is None
    assert client.post("/api/auth/login", json={"email": "ada@example.com", "password": "correct horse battery"}).status_code == 401
    assert db.scalar(select(AuditLog).where(AuditLog.action == "account.deleted")) is not None  # audit trail outlives the account

def test_settings_and_plan(client, ada):
    assert client.patch("/api/settings", headers=ada, json={"timezone": "Africa/Lagos", "currency": "NGN"}).json()["timezone"] == "Africa/Lagos"
    assert client.patch("/api/settings", headers=ada, json={"timezone": "Mars/Base"}).status_code == 422
    s = client.get("/api/settings/subscription", headers=ada).json()
    assert s["plan"]["code"] == "free" and s["usage"]["sources"]["used"] == 0
