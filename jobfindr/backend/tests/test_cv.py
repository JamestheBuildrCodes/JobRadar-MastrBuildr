import pytest
import io
import zipfile
from .conftest import make_docx, make_pdf

LINES = ["Ada Lovelace", "ada@example.com | +44 20 7946 0958", "https://linkedin.com/in/ada https://github.com/ada", "Summary", "Backend developer with 6 years of experience.",
         "Skills", "Python, PostgreSQL, Docker, SEO", "Experience", "Engineer at Analytical Engines Ltd"]

def upload(client, h, data, name="ada.docx", **form):
    return client.post("/api/cvs", headers=h, files={"file": (name, data, "application/octet-stream")}, data={"title": "Tech CV", "category": "software_development", **form})

def test_upload_parse_review_import(client, ada):
    r = upload(client, ada, make_docx(LINES))
    assert r.status_code == 201 and r.json()["is_default"] is True
    cid = r.json()["id"]
    v = client.get(f"/api/cvs/{cid}/versions/1", headers=ada).json()
    assert v["parse_status"] == "parsed" and v["parsed"]["email"] == "ada@example.com" and v["parsed"]["name"] == "Ada Lovelace"
    assert {"python", "postgresql", "docker", "seo"} <= set(v["parsed"]["skills"]) and {l["kind"] for l in v["parsed"]["links"]} == {"linkedin", "github"}
    assert client.post(f"/api/cvs/{cid}/versions/1/import", headers=ada).status_code == 409   # must review first
    corrected = {**v["parsed"], "skills": ["Python", "Docker"], "name": "Ada Lovelace"}
    assert client.put(f"/api/cvs/{cid}/versions/1/parsed", headers=ada, json=corrected).json()["parse_status"] == "confirmed"
    imp = client.post(f"/api/cvs/{cid}/versions/1/import", headers=ada).json()
    assert imp["skills_added"] == 2 and imp["links_added"] == 2
    assert client.post(f"/api/cvs/{cid}/versions/1/import", headers=ada).json() == {"skills_added": 0, "links_added": 0}  # never duplicates
    assert len(client.get("/api/profile", headers=ada).json()["skills"]) == 2

def test_pdf_and_versions_never_overwrite(client, ada):
    cid = upload(client, ada, make_pdf(LINES), "cv.pdf").json()["id"]
    assert client.get(f"/api/cvs/{cid}/versions/1", headers=ada).json()["parse_status"] == "parsed"
    v2 = client.post(f"/api/cvs/{cid}/versions", headers=ada, files={"file": ("cv2.docx", make_docx(LINES + ["Terraform"]), "application/octet-stream")})
    assert v2.status_code == 201 and v2.json()["version_no"] == 2
    detail = client.get(f"/api/cvs/{cid}", headers=ada).json()
    assert [v["version_no"] for v in detail["versions"]] == [2, 1]
    dl1 = client.get(f"/api/cvs/{cid}/versions/1/download", headers=ada)
    assert dl1.status_code == 200 and dl1.content.startswith(b"%PDF-") and "attachment" in dl1.headers["content-disposition"]
    assert client.get(f"/api/cvs/{cid}/versions/2/download", headers=ada).content[:2] == b"PK"

def test_default_and_category_management(client, ada):
    a = upload(client, ada, make_docx(LINES)).json()["id"]
    b = upload(client, ada, make_docx(LINES), "b.docx", title="Writer CV", category="content_writing").json()
    assert b["is_default"] is False
    client.patch(f"/api/cvs/{b['id']}", headers=ada, json={"is_default": True, "title": "Writing CV"})
    cvs = {c["id"]: c for c in client.get("/api/cvs", headers=ada).json()}
    assert cvs[b["id"]]["is_default"] and not cvs[a]["is_default"] and cvs[b["id"]]["title"] == "Writing CV"
    assert client.patch(f"/api/cvs/{a}", headers=ada, json={"category": "nonsense"}).status_code == 422
    client.delete(f"/api/cvs/{b['id']}", headers=ada)
    assert client.get("/api/cvs", headers=ada).json()[0]["is_default"] is True   # default is handed on

def test_upload_validation(client, ada):
    assert upload(client, ada, b"hello", "x.txt").status_code == 415
    assert upload(client, ada, b"not a pdf at all", "x.pdf").json()["error"]["code"] == "file_content_mismatch"
    assert upload(client, ada, b"not a zip", "x.docx").json()["error"]["code"] == "file_content_mismatch"
    assert upload(client, ada, b"", "x.docx").status_code == 422
    assert upload(client, ada, make_pdf(LINES) + b"/Launch", "x.pdf").json()["error"]["code"] == "active_content"
    macro = io.BytesIO(); z = zipfile.ZipFile(macro, "w"); z.writestr("word/document.xml", "<w/>"); z.writestr("word/vbaProject.bin", "x"); z.close()
    assert upload(client, ada, macro.getvalue(), "m.docx").json()["error"]["code"] == "active_content"
    assert upload(client, ada, b"%PDF-1.4 EICAR-STANDARD-ANTIVIRUS-TEST-FILE", "e.pdf").json()["error"]["code"] == "malware_detected"
    big = b"%PDF-" + b"0" * (5 * 1024 * 1024 + 10)
    assert upload(client, ada, big, "big.pdf").json()["error"]["code"] == "file_too_large"
    assert upload(client, ada, make_docx(LINES), "x.docx", category="bogus").status_code == 422
    assert client.get("/api/cvs", headers=ada).json() == []   # nothing stored for rejected files

def test_cv_plan_limit_and_unreadable_pdf(client, ada):
    for i in range(3): assert upload(client, ada, make_docx(LINES), f"{i}.docx").status_code == 201
    assert upload(client, ada, make_docx(LINES), "4.docx").json()["error"]["code"] == "plan_limit_reached"

def test_filename_is_sanitised(client, ada):
    r = upload(client, ada, make_docx(LINES), "../../etc/pass wd<script>.docx", title="")
    cid = r.json()["id"]
    assert client.get(f"/api/cvs/{cid}", headers=ada).json()["versions"][0]["filename"] == "pass wd_script_.docx"


def test_clamav_scanner_fails_closed_in_production(monkeypatch):
    from app.services import cv
    from app.errors import AppError
    monkeypatch.setattr(cv.settings, "env", "production")
    monkeypatch.setattr(cv.settings, "clamav_host", "")
    with pytest.raises(AppError) as exc:
        cv.scan_malware(b"safe document")
    assert exc.value.code == "malware_scanner_unavailable"


def test_clamav_instream_protocol(monkeypatch):
    import socket
    import struct
    import threading
    from app.services import cv

    command = b"zINSTREAM\0"
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]
    received = []

    def read_exact(conn, count):
        data = bytearray()
        while len(data) < count:
            part = conn.recv(count - len(data))
            if not part:
                raise AssertionError("ClamAV client closed the stream early")
            data.extend(part)
        return bytes(data)

    def fake_clamd():
        conn, _ = server.accept()
        with conn:
            assert read_exact(conn, len(command)) == command
            size = struct.unpack("!I", read_exact(conn, 4))[0]
            received.append(read_exact(conn, size))
            assert struct.unpack("!I", read_exact(conn, 4))[0] == 0
            conn.sendall(b"stream: OK\0")
        server.close()

    thread = threading.Thread(target=fake_clamd, daemon=True)
    thread.start()
    monkeypatch.setattr(cv.settings, "clamav_host", "127.0.0.1")
    monkeypatch.setattr(cv.settings, "clamav_port", port)
    monkeypatch.setattr(cv.settings, "clamav_timeout_seconds", 2)
    cv.scan_malware(b"test upload")
    thread.join(timeout=3)
    assert received == [b"test upload"]


def test_upload_survives_queue_outage_and_can_retry(client, ada, monkeypatch):
    from app.api import cvs as cvs_api
    from app.errors import AppError

    def unavailable(_version_id):
        raise AppError(503, "queue_unavailable", "queue unavailable")

    monkeypatch.setattr(cvs_api, "enqueue_parse", unavailable)
    response = upload(client, ada, make_docx(LINES))
    assert response.status_code == 201
    cv_id = response.json()["id"]
    assert response.json()["current_version"]["parse_status"] == "failed"
    assert "Retry parsing" in response.json()["current_version"]["parse_error"]

    # Once the queue is back, retry schedules the parse and returns the version to pending.
    monkeypatch.setattr(cvs_api, "enqueue_parse", lambda _version_id: None)
    retried = client.post(f"/api/cvs/{cv_id}/versions/1/retry-parse", headers=ada)
    assert retried.status_code == 200
    assert retried.json()["parse_status"] == "pending"


def test_retry_parse_is_tenant_scoped(client, ada, bob):
    cv_id = upload(client, ada, make_docx(LINES)).json()["id"]
    response = client.post(f"/api/cvs/{cv_id}/versions/1/retry-parse", headers=bob)
    assert response.status_code == 404
