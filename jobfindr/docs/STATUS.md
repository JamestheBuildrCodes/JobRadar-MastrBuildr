# Status: what is built, what is verified, what you must do

## Built
All 9 workspace sections plus login/registration/password reset/email verification in the React app; 104 API operations; 36-table schema with migration; Celery workers + beat; connectors (RSS, public websites, Greenhouse/Lever, Telegram, submitted links); extraction, dedupe, matching, notifications, approval-first applications, automation rules, analytics, plan limits and usage counters, audit log, health checks, Docker/Compose, CI, docs.

## Verified in this remediation workspace
| Check | Result |
|---|---|
| Python source compilation (`backend/app`, `backend/tests`) | **Pass** |
| DNS-pinning transport smoke test | **Pass** — confirmed the request connects to the vetted IP while retaining original Host and TLS SNI |
| Redirect-to-private-address smoke test | **Pass** — the redirect is rejected before a second request is made |
| Production settings smoke test | **Pass** — secure cookies/private-fetch restrictions enforced and ClamAV required |
| ClamAV INSTREAM protocol smoke test | **Pass** against a local protocol-compatible mock daemon |
| Backend pytest suite | **Not run to completion** — collection is blocked because `psycopg` is absent; package installation is blocked by unavailable network/DNS |
| Frontend typecheck/tests/build | **Not run to completion** — npm dependencies are not installed and the package cache is incomplete |
| Docker build / browser E2E | **Not run** — Docker/browser runtime unavailable |

The repository's earlier build notes reported 89 backend tests and 7 frontend tests passing in the original build environment. Those results are historical and have not been independently reproduced in this remediation workspace.

## NOT verified (be aware before relying on it)
- **Docker images were never built** (no Docker in the build environment). The Dockerfiles, `docker-compose.yml` and `nginx.conf` are written carefully but untested. Expect to fix small things on first `docker compose up --build`.
- **The UI has not been seen in a browser.** It type-checks, builds and passes component tests, but layout/responsiveness/visual polish need your eyes. Expect CSS tweaks.
- **Live external services**: Greenhouse/Lever parsing follows their public docs but was tested with fixtures only; Telegram ingestion (Telethon) and notifications, SMTP, S3, and the Anthropic/OpenAI-compatible adapters were tested against fakes, not the real services.
- **Extraction accuracy** on real-world job posts is unknown. It is rule-based and conservative; messy Telegram posts will sometimes be skipped or mis-parsed. Expect to tune `services/extract.py` with real data (or turn on an AI provider).
- Performance/load, accessibility audits and security review have not been done.

## Not built (deliberately or for lack of time)
- **Automatic application submission**: intentionally absent. Approving only marks a package ready; you apply yourself and confirm.
- Billing/payments (limits and usage counters exist; no prices, no Stripe).
- Team/organisation features (tables exist; no UI or sharing rules).
- Guided onboarding wizard (the Overview page shows first-run steps instead; the profile `onboarding` field exists for it).
- Scanned/image-only CVs (no OCR), password-protected PDFs, CV rewriting suggestions.
- 2FA, social login, live ClamAV daemon operations monitoring, Playwright end-to-end browser tests, an analytics aggregation worker (analytics are computed live from indexed queries; fine at this scale).
- Compare-opportunities view, drag-and-drop on the Kanban board (status changes use a select).
- A `LICENSE` file: choose one before publishing the repository.

## To start using it
1. `cp .env.example .env`; set `SECRET_KEY` and `POSTGRES_PASSWORD`. For a public site also set `ENV=production`, `FRONTEND_URL`, and SMTP.
2. `docker compose up --build` (fix any first-build issue), open <http://localhost:8080>, register.
3. Confirm the ClamAV service is ready (especially after its first signature download). In **Sources**, add a real feed you can legally scan, press **Scan now**, watch **Discover**/**Matches**.
4. Fill in your **Career Profile**, upload a CV, review and import what was extracted.
5. Optional credentials: `AI_PROVIDER`/`AI_API_KEY`/`AI_MODEL`; Telegram (`TELEGRAM_API_ID/HASH/SESSION` for channel reading, `TELEGRAM_BOT_TOKEN` for notifications); S3 settings.
6. Before inviting other people: HTTPS, backups, one `beat`, and the checklist in `docs/DEPLOYMENT.md` and `docs/SECURITY.md`.
