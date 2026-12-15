# Security notes

## Implemented (and covered by tests unless marked)
- **Passwords**: Argon2id; minimum length and a small deny-list; constant-time-ish login with no account enumeration.
- **Sessions**: 20-minute access JWT (HS256, `sid` claim) + rotating opaque refresh token stored hashed. The refresh token is an `httpOnly`, `SameSite=Strict`, `Secure` (in production) cookie scoped to `/api/auth`. Reusing a rotated token revokes the whole token family. Logout and password reset revoke sessions server-side, and the access token is checked against its session on every request.
- **Authorisation**: every user-owned query filters by the caller's id; other users' ids return `404`. 37 cross-tenant probes plus list/leak/attach/delete tests.
- **Input validation**: Pydantic bounds everywhere; strict URL schemes; CV uploads validated by extension *and* magic bytes, size limit, zip-bomb check, macro/launch-action rejection, sanitised filenames, private storage keys, and ClamAV INSTREAM malware scanning (production fails closed if unavailable).
- **SSRF**: scheme allow-list, no credentials in URLs, every resolved address must be public and pinned to the actual connection (no second DNS lookup), original Host/TLS SNI preserved, environment proxies disabled, redirects re-resolved and re-validated hop by hop, response size and time limits, `robots.txt` respected (5xx on robots = stay out).
- **Prompt injection**: external text is sanitised, flagged, wrapped as inert `<untrusted_data>`, model has no tools, outputs are schema-validated, skills/numbers must be grounded in the source or profile.
- **Rate limiting**: Redis fixed-window on auth, scanning, URL submission and recompute endpoints (falls back to per-process counters if Redis is unreachable).
- **Headers / errors**: `nosniff`, `DENY` framing, `no-store` on API responses, uniform error body with request id and no stack traces.
- **Secrets**: only from environment; production refuses to start with a weak `SECRET_KEY`; `httpx` request logging is silenced because Telegram bot URLs contain the token; passwords, tokens and document text are never written to logs or audit metadata.
- **Audit log** of registration, login (success/failure), password changes, CV uploads/downloads/deletes, source changes, approvals, submissions-confirmed and account deletion. It outlives the account.
- **Data deletion**: account deletion removes stored files first, then all tenant rows by cascade; expired tokens/sessions and old raw source text are purged nightly (`raw_item_retention_days`).

## Known gaps — decide before going public
- **Malware scanner operations**: ClamAV is now integrated, but live-daemon integration, signature database freshness monitoring, and scanner outage alerting still need verification in the deployed environment.
- **SSRF defence in depth**: the application pins vetted DNS results, but an egress firewall/network policy is still recommended to prevent access to internal services if a future code path bypasses the safe fetcher.
- **No 2FA**, no account lockout beyond rate limits, no CAPTCHA on registration.
- **CORS/CSRF**: the intended deployment is same-origin behind nginx; if you split origins, review `CORS_ORIGINS` and cookie `SameSite`.
- **Email verification is not enforced** by default (`REQUIRE_VERIFIED_EMAIL=false`).
- **Encryption at rest** is delegated to your database/volume/bucket configuration.
- **Dependencies** are pinned but not continuously scanned; enable Dependabot/`pip-audit`/`npm audit` in your repository.
- This has not had an independent security review or penetration test.
