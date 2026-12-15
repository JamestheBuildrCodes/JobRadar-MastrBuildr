# Merge notes: the ChatGPT project vs. this one

Two projects were combined. This records what each contributed and why the final shape is what it is. The ChatGPT project was assessed **by reading its code**; it was not run.

## What the ChatGPT project was
A compact scaffold (~560 lines excluding the landing page): FastAPI + SQLAlchemy + Celery, a Vite/React app, Docker Compose, honest README. Backend ≈ 330 lines, one test (matching), integer ids, JWT access token only, migration created with `create_all`, React app in a few very long lines, the landing page embedded as a static reference.

## What was kept from it
- **Design system**: `styles.css` (tokens, sidebar, cards, auth shell, buttons) is the base of the new frontend stylesheet; new components extend it in `app.css`.
- **Landing page** with its `/app` call-to-action links, wired to the new `/app/#/register`.
- **Hero asset**, brand mark and auth-screen composition.
- **Compose shape**: a `web` service in front of the API, plus the idea of a seed/demo path (replaced by real empty states).
- **Prompt discipline** for drafting (only use verified facts), which became the grounded-drafting checks in `ai/tasks.py`.

## What was replaced, and why
| Topic | ChatGPT project | This project |
|---|---|---|
| IDs | integers (enumerable) | UUIDs |
| Sessions | access token only, no logout/refresh | rotating refresh tokens with reuse detection, server-side logout, verification, reset |
| Tenancy | per-user matches, but global job creation endpoint and global counters | jobs visible only via the user's own sources; 37 cross-user probes tested |
| Scheduler | `scan_all_sources` selects two columns with `scalars()` and then unpacks tuples, which fails at runtime | `dispatch_due_scans` with row locks, claim-before-enqueue, stale-run recovery; verified against a real worker and beat |
| Scan failures | not isolated | per-item savepoints, backoff, error status, notifications |
| Dedupe | URL only | URL + fingerprint + similarity, provenance rows |
| Migrations | `create_all` | Alembic migration verified up/down on PostgreSQL |
| JWT library | `python-jose` | `PyJWT` |
| Uploads | extension check | magic bytes, size, zip-bomb, macro/active-content checks, versioning |
| Tests | 1 | 89 backend + 7 frontend, plus a real-services end-to-end script |
| Frontend | single-file state router | HashRouter app: 9 sections + auth, typed API client with silent refresh |

## What neither project has
Real-world validation. See `STATUS.md`.
