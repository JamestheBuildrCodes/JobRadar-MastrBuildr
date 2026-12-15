# Architecture

```
Browser ── nginx (web) ──┬── /            static landing page (approved design)
                         ├── /app/        React SPA (HashRouter), calls /api on the same origin
                         └── /api/*  ───► FastAPI (api) ──► PostgreSQL
                                              │  enqueue
                                              ▼
                                           Redis ◄── Celery worker(s)  ──► PostgreSQL, file storage, external sources
                                              ▲
                                           Celery beat (one instance: dispatches due scans, delivers notifications, maintenance)
```
Each box is a separate container/process and can be scaled or replaced independently. The API never runs scraping or model calls inside a request: it returns `202` and a worker does the work.

## Backend layout (`backend/app`)
| Path | Responsibility |
|---|---|
| `api/` | Thin HTTP routers: validation in, serialisation out. One module per area (`auth, users, profile, cvs, sources, jobs, matches, applications, approvals, automation, notifications, analytics`). |
| `services/` | Business logic: `auth`, `cv`, `extract`, `dedupe`, `ingest`, `matching`, `applications`, `automation`, `notifications`, `usage` (plan limits), `pipeline`. |
| `connectors/` | One module per source type behind a common interface (`rss, website, ats, telegram`). A failing connector raises and is recorded on the scan run; it cannot stop other sources. |
| `ai/` | Provider adapters (`anthropic`, `openai_compatible`, or none), prompt-injection defences, extraction refinement and drafting with deterministic fallbacks. |
| `storage/` | `LocalStorage` and `S3Storage` behind one interface; keys are `u/<user_id>/resumes/...`. |
| `workers/` | Celery app (4 queues: `critical, default, scan, ai`), tasks, enqueue helpers. |
| `models/` | SQLAlchemy models; Alembic migration `0001` is the single source of schema truth. |

## Data model (36 tables)
Identity & tenancy: `users`, `organizations`, `organization_members`, `user_settings`, `refresh_sessions`, `auth_tokens`.
Career: `career_profiles`, `experiences`, `education`, `skills`, `certifications`, `projects`, `professional_links`, `resumes`, `resume_versions`.
Discovery: `job_sources`, `source_scan_runs`, `source_items` (raw item + provenance), `jobs` (global), `job_skills`.
Per-user job state: `job_matches`, `saved_jobs`, `dismissed_jobs`.
Applications: `applications`, `application_documents`, `application_answers`, `application_events`, `approval_requests`.
Automation & comms: `automation_rules`, `notifications`, `notification_preferences`.
Platform: `plans`, `subscriptions`, `usage_counters`, `ai_usage_records`, `audit_logs`.

Key decisions
- **UUID primary keys** everywhere (no enumerable ids).
- **Tenant key on every user-owned table** (`user_id`, indexed, `ON DELETE CASCADE`). `organizations`/`organization_members` exist and each user gets a personal organisation, so teams can be added without a rewrite; the UI and permissions for shared workspaces are not built.
- **Global jobs, private views.** `jobs` is shared so the same posting is stored once. A user can read a job only if one of *their* `source_items` points at it. Matches, saves, dismissals and applications are per user.
- **Provenance is kept.** Every sighting is a `source_items` row (source, URL, hash, time), even when the job is a duplicate.
- **Uniqueness enforced in the database** (source per user, skill per user, match per user+job, notification dedupe key, canonical URL, job fingerprint).

## Pipeline (`services/ingest.py`)
`scan_source` task → connector `fetch` → for each item (own savepoint): hash check (unchanged items are skipped) → `extract_candidate` → validate → optional LLM refinement → `find_duplicate` (normalised URL → fingerprint → same company + title similarity) → merge or create → `after_job_linked` (match → notify → automation).
Failures: transient (timeouts, 5xx) retry with exponential backoff; permanent failures back off the schedule and flag the source `error` after 5 consecutive failures, with an in-app notification. Stale `running` runs are recovered by the dispatcher.

## Matching (`services/matching.py`)
Seven weighted dimensions (skills .40, role .12, experience .14, seniority .08, location .12, salary .06, employment .08). A dimension with unknown inputs is dropped and the rest renormalised; `confidence` reports how much weight was knowable. Output includes matched/missing skills, concerns, a plain-language explanation and a suggested CV (category match, then skill overlap, then default). The score is labelled `heuristic-v1` in the API and UI.

## AI (`ai/`)
Off by default (`AI_PROVIDER=none`); every capability has a rule-based fallback. When configured, the LLM may (a) fill gaps in a job extraction (skills must literally appear in the post), (b) draft a cover letter from verified profile facts. Outputs are validated and rejected if they add facts (e.g. new numbers) or the source text contained injection patterns. Usage is recorded in `ai_usage_records` and limited by plan.
