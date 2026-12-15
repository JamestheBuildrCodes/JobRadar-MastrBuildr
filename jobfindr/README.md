# Job Findr

AI-assisted job discovery, career profile and application management, built as a multi-tenant SaaS.
One career profile · many job sources · explainable matching · **applications that always wait for your approval**.

```
frontend/   Vite + React + TypeScript app (landing page at /, workspace at /app/) in the approved Job Findr design
backend/    FastAPI + SQLAlchemy + Alembic + Celery (PostgreSQL, Redis)
docs/       architecture, security, deployment, status, merge notes
```

## Quick start (Docker)

```bash
cp .env.example .env
# edit .env: set SECRET_KEY (python -c "import secrets;print(secrets.token_urlsafe(48))") and POSTGRES_PASSWORD
docker compose up --build
```
Open <http://localhost:8080> (landing page) → **Get early access** → create an account at `/app/`.
API docs: <http://localhost:8080/api/docs>. The compose file runs: `db`, `redis`, `clamav` (malware scanning for uploaded CVs), `api` (applies migrations on start), `worker`, `beat` (exactly one) and `web`. The ClamAV daemon downloads its signature database on first startup; CV uploads remain unavailable until it is ready.

In development, email defaults to the `console` backend (links are written to the API log). Production startup requires SMTP and a configured ClamAV scanner; see `docs/DEPLOYMENT.md`.

## Local development (no Docker for the app)

```bash
docker compose up -d db redis          # or use your own PostgreSQL 16 + Redis
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export DATABASE_URL=postgresql+psycopg://jobfindr:<password>@localhost:5432/jobfindr REDIS_URL=redis://localhost:6379/0
alembic upgrade head
uvicorn app.main:app --reload          # terminal 1  (port 8000)
celery -A app.workers.celery_app.celery worker -Q critical,default,scan,ai -c 2 --loglevel=INFO   # terminal 2
celery -A app.workers.celery_app.celery beat --loglevel=INFO                                        # terminal 3
cd ../frontend && npm ci && npm run dev   # http://localhost:5173  (proxies /api to :8000)
```
To scan a feed on your own machine set `ALLOW_PRIVATE_FETCH=true` (development only; ignored in production).

## Tests

```bash
cd backend  && python -m pytest                  # 89 tests; needs PostgreSQL + Redis (TEST_DATABASE_URL, default jobfindr_test)
cd backend  && python scripts/e2e_worker.py      # real API + Celery worker + beat against your Postgres/Redis
cd frontend && npm test && npm run typecheck && npm run build
```
CI (`.github/workflows/ci.yml`) runs both suites on every push.

## What it does

| Area | Summary |
|---|---|
| Accounts | Register, login, refresh-token rotation with reuse detection, logout that really ends sessions, email verification, password reset, account deletion (files + data), audit log. |
| Tenancy | Every user-owned row carries `user_id`; all access goes through ownership checks. Jobs are a shared global table, but a user only sees jobs found through *their own* sources. 37 cross-user probes are tested. |
| Profile & CVs | Structured profile, skills, experience, education, certifications, projects, links; PDF/DOCX upload with content validation, versioning (never overwritten), heuristic parsing, review-then-import. |
| Sources | RSS/Atom (with feed discovery), public career pages (schema.org JobPosting, robots.txt respected), Greenhouse/Lever public boards, Telegram channels (needs your API credentials), user-submitted links. SSRF-protected fetching. |
| Pipeline | collect → classify → extract → normalise → validate → **deduplicate** (URL, fingerprint, similarity) → save → match → notify, run by Celery workers with retries and backoff. |
| Matching | Transparent, deterministic scoring across skills, role, experience, seniority, location, pay and employment type. Unknown ≠ mismatch. Optional LLM only helps read messy posts and draft text. |
| Applications | 11-stage pipeline with history, prepare drafts (cover letter, email, answers from verified profile facts only), **approval queue**, and an explicit "I submitted this" confirmation. Nothing is ever auto-submitted. |
| Automation | Rules for scanning, matching, notifying and preparing drafts for approval. |
| Notifications | In-app, email, Telegram; thresholds, categories, quiet hours, daily/weekly digests, de-duplication. |
| Analytics | Computed from real records; "n/a" (not zero) when data does not exist. |
| Plans | Configurable limits and usage counters (no prices; billing is not integrated). |

Read **`docs/STATUS.md`** for exactly what is verified, what is not, and what you must provide to go live.
