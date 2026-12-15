# Job Findr engineering remediation log

Date: 2026-12-15

## Changes made in this pass

### Backend
- Production settings now fail closed unless a strong secret, HTTPS frontend URL, configured SMTP backend, real sender address, enabled rate limiting, ClamAV host, and a non-placeholder Job Findr fetch identity are supplied.
- Outbound HTTP fetching now pins the vetted DNS result into the connection URL, preserves the original HTTP Host header and TLS SNI, disables environment proxy inheritance, and re-resolves/revalidates each redirect. This closes the previous DNS check/connect race in the application fetch path.
- CV uploads now use ClamAV daemon INSTREAM scanning. Production fails closed if the scanner is missing or unreachable; the Docker Compose stack includes a persistent ClamAV service. Readiness reports scanner availability in production.
- Added a frontend error boundary so unexpected render failures show a recoverable error state instead of leaving a blank application.
- Production continues to force secure cookies and disable private-network URL fetching.
- Generic website pages are no longer automatically ingested as job postings when schema.org JobPosting data is absent. The fallback now requires a title, a minimum amount of body text, and multiple job-specific signals. This reduces homepage/blog noise and false-positive jobs.
- Removed the Redis runtime snapshot accidentally included in the source archive and added Redis snapshot patterns to `.gitignore`.
- Added regression tests for conservative website fallback and production configuration guards.

### Frontend
- Fixed email verification side effects being triggered inside a `useState` initializer. Verification now runs in `useEffect`, and ignores state updates after unmount.
- Failed refresh requests now clear the in-memory access token instead of leaving a potentially stale token behind.

## Verification performed
- Python source compilation: passed (`python -m compileall -q backend/app backend/tests`).
- Production configuration guard smoke test: passed for both rejected incomplete configuration and accepted configured production settings.
- DNS-pinning transport smoke test: passed using an HTTPX mock transport; it verified that the socket URL uses the pinned IP while Host and TLS SNI retain the original hostname. Production config smoke test: confirmed that ClamAV is mandatory.
- Full backend pytest suite: blocked at collection because the execution environment does not have `psycopg` installed and outbound package installation/DNS is unavailable. PostgreSQL and Redis services are also unavailable here.
- Frontend typecheck/build: blocked because npm dependency installation timed out and `@types/node` / Vite type declarations are absent.
- Docker image build and end-to-end browser testing: not run because Docker/browser runtime is unavailable.

## Still required before public launch
- Run the complete CI suite in GitHub Actions with PostgreSQL and Redis services.
- Run integration tests against a live ClamAV daemon and verify scanner database freshness/availability monitoring.
- Run controlled DNS-rebinding integration tests and an egress-firewall review as defence in depth.
- Verify frontend flows in a real browser, including registration, login, email verification, password reset, CV upload, source creation, scan, match, application drafting, approval and notification.
- Configure production SMTP, persistent private file storage, database, Redis, HTTPS, domain, monitoring, backups and restore procedures.
- Add dependency and secret scanning, rate/load testing, and a production incident/rollback plan.
- Configure AI provider credentials and Telegram credentials only if those optional integrations are required at launch.

This log intentionally distinguishes source changes from checks that could not be run in this environment. It is not a production-readiness certification.

## Additional continuation pass

- CV uploads and new CV versions now clean up the stored object if the database commit fails, preventing orphaned private files from failed transactions.
- A temporary parse-queue outage no longer makes a successfully committed CV upload appear to have failed. The CV is retained with an explicit failed parse state, and users can retry parsing from the CV review drawer.
- Added a tenant-scoped `POST /api/cvs/{resume_id}/versions/{n}/retry-parse` endpoint. Only failed parses can be retried; pending jobs cannot be enqueued repeatedly through this endpoint.
- Production configuration now requires verified email and rejects wildcard CORS origins when credentialed requests are enabled.
- Added regression coverage for queue-outage upload behaviour, retry handling, tenant isolation, verified-email enforcement and wildcard CORS rejection.
- Re-ran Python source compilation and a production-settings smoke test; both passed. Full pytest remains blocked by the missing `psycopg` runtime dependency in this execution environment. Frontend typecheck/build and browser E2E remain unverified because dependencies and a browser runtime are not available here.
