"""CV handling: upload validation, text extraction, heuristic parsing and versioned storage. Original files are never overwritten."""
import hashlib
import io
import os
import re
import socket
import struct
import uuid
import zipfile
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..config import settings
from ..errors import AppError
from ..models import Resume, ResumeVersion
from ..storage import get_storage
from .skills import extract_skills

TYPES = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
SECTION_RE = re.compile(r"^(summary|profile|about me|professional summary|experience|work experience|employment( history)?|education|skills|projects|certifications?)\s*:?$", re.I)

def safe_filename(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._ -]", "_", os.path.basename(name or "cv"))[:200] or "cv"

def scan_malware(data: bytes) -> None:
    """Scan uploaded bytes with ClamAV's clamd INSTREAM protocol; fail closed on scanner errors."""
    host = settings.clamav_host
    if not host:
        if settings.env == "production":
            raise AppError(503, "malware_scanner_unavailable", "File scanning is temporarily unavailable. Please try again later.")
        # Development can run without ClamAV, but still catches the standard test signature.
        if b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE" in data:
            raise AppError(422, "malware_detected", "The file was rejected by the security scan.")
        return
    try:
        with socket.create_connection((host, settings.clamav_port), timeout=settings.clamav_timeout_seconds) as conn:
            conn.settimeout(settings.clamav_timeout_seconds)
            conn.sendall(b"zINSTREAM\0")
            view = memoryview(data)
            for offset in range(0, len(data), 64 * 1024):
                chunk = view[offset:offset + 64 * 1024]
                conn.sendall(struct.pack("!I", len(chunk)))
                conn.sendall(chunk)
            conn.sendall(struct.pack("!I", 0))
            response_bytes = bytearray()
            while len(response_bytes) < 4096:
                part = conn.recv(1024)
                if not part:
                    break
                response_bytes.extend(part)
                if b"\0" in part or b"\n" in part:
                    break
            response = bytes(response_bytes).rstrip(b"\0\r\n").decode("utf-8", "replace").strip()
    except (OSError, TimeoutError) as e:
        raise AppError(503, "malware_scanner_unavailable", "File scanning is temporarily unavailable. Please try again later.") from e
    if response.endswith("FOUND"):
        raise AppError(422, "malware_detected", "The uploaded file was rejected by the malware scanner.")
    if not response.endswith("OK"):
        raise AppError(503, "malware_scanner_error", "The file could not be verified by the malware scanner.")


def validate_upload(filename: str, data: bytes) -> str:
    ext = (filename.rsplit(".", 1)[-1] if "." in filename else "").lower()
    if ext not in TYPES:
        raise AppError(415, "unsupported_file_type", "Only PDF and DOCX files are supported.")
    if not data:
        raise AppError(422, "empty_file", "The file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise AppError(413, "file_too_large", f"Files must be {settings.max_upload_bytes // 1024 // 1024} MB or smaller.")
    if ext == "pdf":
        if not data.startswith(b"%PDF-"):
            raise AppError(415, "file_content_mismatch", "This file is not a valid PDF.")
        if re.search(rb"/(Launch|EmbeddedFile|RichMedia)\b", data):
            raise AppError(422, "active_content", "PDFs with embedded files or launch actions are not accepted.")
    else:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if "word/document.xml" not in z.namelist() or sum(i.file_size for i in z.infolist()) > 60 * 1024 * 1024:
                    raise AppError(415, "file_content_mismatch", "This file is not a valid DOCX document.")
                if any(n.lower().endswith(("vbaproject.bin",)) for n in z.namelist()):
                    raise AppError(422, "active_content", "Documents with macros are not accepted.")
        except zipfile.BadZipFile:
            raise AppError(415, "file_content_mismatch", "This file is not a valid DOCX document.")
    scan_malware(data)
    return ext

def extract_text(data: bytes, ext: str) -> str:
    if ext == "pdf":
        from pypdf import PdfReader
        r = PdfReader(io.BytesIO(data))
        if r.is_encrypted:
            raise ValueError("The PDF is password protected.")
        return "\n".join((p.extract_text() or "") for p in r.pages[:30])
    from docx import Document
    d = Document(io.BytesIO(data))
    parts = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            parts.append(" | ".join(c.text for c in row.cells))
    return "\n".join(parts)

def parse_text(text: str) -> dict:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text)
    phone = re.search(r"(?<!\d)\+?\d[\d\s().-]{7,}\d(?!\d)", text)
    links = []
    for u in dict.fromkeys(re.findall(r"https?://[^\s)>\]]+|(?:www\.)?(?:linkedin|github)\.com/[^\s)>\]]+", text)):
        u = u.rstrip(".,;")
        kind = "linkedin" if "linkedin.com" in u else "github" if "github.com" in u else "website"
        links.append({"kind": kind, "url": u if u.startswith("http") else "https://" + u})
    name = next((l for l in lines[:5] if re.fullmatch(r"[A-Za-z][A-Za-z.'’-]+(?: [A-Za-z][A-Za-z.'’-]+){1,3}", l) and not SECTION_RE.match(l)), "")
    sections, cur = {}, None
    for l in lines:
        if SECTION_RE.match(l):
            cur = re.sub(r"[^a-z]", "", l.lower().split()[0]); sections[cur] = []
        elif cur and len(sections[cur]) < 60:
            sections[cur].append(l)
    years = [int(x) for x in re.findall(r"(\d{1,2})\+?\s*years", text, re.I)]
    summary = " ".join((sections.get("summary") or sections.get("profile") or sections.get("professional") or sections.get("about") or [])[:4])
    warnings = []
    if len(text.strip()) < 80: warnings.append("Very little text could be extracted. Scanned or image-only CVs are not supported yet.")
    return {"name": name, "email": email.group(0) if email else "", "phone": phone.group(0).strip() if phone else "", "links": links[:8],
            "skills": extract_skills(text), "years_experience": max(years) if years else None, "summary": summary[:1000],
            "sections": {k: v for k, v in sections.items() if k in ("experience", "work", "employment", "education", "projects", "certifications", "certification")},
            "warnings": warnings, "reviewed": False}

def add_version(db: Session, user, resume: Resume, filename: str, data: bytes, ext: str) -> ResumeVersion:
    n = (resume.current_version_no or 0) + 1
    key = f"u/{user.id}/resumes/{resume.id}/v{n}-{uuid.uuid4().hex}.{ext}"
    get_storage().put(key, data, TYPES[ext])
    v = ResumeVersion(resume_id=resume.id, user_id=user.id, version_no=n, filename=safe_filename(filename), content_type=TYPES[ext], size_bytes=len(data),
                      sha256=hashlib.sha256(data).hexdigest(), storage_key=key)
    resume.current_version_no = n
    db.add(v); db.flush()
    return v

def parse_version(db: Session, version_id) -> None:
    v = db.get(ResumeVersion, version_id)
    if v is None: return
    try:
        ext = "pdf" if v.content_type == TYPES["pdf"] else "docx"
        text = extract_text(get_storage().get(v.storage_key), ext)
        v.extracted_text, v.parsed, v.parse_status, v.parse_error = text[:200000], parse_text(text), "parsed", ""
    except Exception as e:
        v.parse_status, v.parse_error = "failed", (str(e) or e.__class__.__name__)[:300]
    db.flush()
