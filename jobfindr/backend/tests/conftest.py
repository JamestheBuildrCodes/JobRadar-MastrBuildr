import io
import os
import tempfile
import pytest

os.environ.update(DATABASE_URL=os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://jf:jf@localhost:5432/jobfindr_test"), MAIL_BACKEND="memory",
                  RATE_LIMIT_ENABLED="false", CELERY_TASK_ALWAYS_EAGER="1", STORAGE_LOCAL_PATH=tempfile.mkdtemp(prefix="jf-test-"),
                  SECRET_KEY="test-secret-key-test-secret-key-0123456789", FETCH_DELAY_SECONDS="0", AI_PROVIDER="none")

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from app import net
REAL_ASSERT_PUBLIC_URL = net.assert_public_url
REAL_SAFE_GET = net.safe_get
from app.db import SessionLocal, engine
from app.mailer import MemoryMailer
from app.main import app

@pytest.fixture(scope="session", autouse=True)
def schema():
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "base"); command.upgrade(cfg, "head")  # the migrations themselves are under test
    yield

@pytest.fixture(autouse=True)
def clean():
    with engine.begin() as c:
        names = [r[0] for r in c.execute(text("select tablename from pg_tables where schemaname='public' and tablename not in ('alembic_version','plans')"))]
        c.execute(text("TRUNCATE " + ",".join(f'"{n}"' for n in names) + " CASCADE"))
    MemoryMailer.outbox.clear()
    yield

@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c

@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s

@pytest.fixture(autouse=True)
def fake_network(monkeypatch):
    """No test touches the real network: URLs are 'public', robots allow everything, and fetches are served from a dict."""
    pages: dict = {}
    monkeypatch.setattr(net, "assert_public_url", lambda u: u)
    monkeypatch.setattr(net, "robots_allowed", lambda u: not pages.get("__robots_block__"))
    def fake_get(url, **kw):
        if url not in pages: raise net.FetchError("HTTP 404 from example.test")
        body = pages[url]
        if isinstance(body, Exception): raise body
        return (body if isinstance(body, bytes) else body.encode()), "text/xml", url
    monkeypatch.setattr(net, "safe_get", fake_get)
    return pages

def signup(client, email="ada@example.com", name="Ada Lovelace"):
    r = client.post("/api/auth/register", json={"email": email, "password": "correct horse battery", "full_name": name})
    assert r.status_code == 201, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}

@pytest.fixture
def ada(client): return signup(client, "ada@example.com", "Ada Lovelace")
@pytest.fixture
def bob(client): return signup(client, "bob@example.com", "Bob Builder")

def make_docx(lines):
    from docx import Document
    d = Document()
    for l in lines: d.add_paragraph(l)
    b = io.BytesIO(); d.save(b); return b.getvalue()

def make_pdf(lines):
    from reportlab.pdfgen import canvas
    b = io.BytesIO(); c = canvas.Canvas(b); y = 800
    for l in lines: c.drawString(60, y, l); y -= 18
    c.save(); return b.getvalue()

RSS = """<?xml version="1.0"?><rss version="2.0"><channel><title>Jobs</title>%s</channel></rss>"""
def rss_item(title, link, desc, guid=None):
    return f"<item><title>{title}</title><link>{link}</link><guid>{guid or link}</guid><description><![CDATA[{desc}]]></description></item>"

JOB_DESC = """<p>We are hiring a Senior Python Developer to join our team. Fully remote, full-time.</p><p>Salary: $90,000 - $120,000 per year</p>
<h3>Requirements</h3><ul><li>5+ years of experience with Python and PostgreSQL</li><li>Docker and AWS</li></ul>
<h3>Responsibilities</h3><ul><li>Build APIs</li><li>Review code</li></ul><p>Apply: https://acme.test/apply/1 Location: Remote, Germany</p>"""
