# Deployment

## Minimum production checklist
1. HTTPS in front of the `web` container (Caddy, Traefik, a cloud load balancer or Cloudflare). Cookies are `Secure` when `ENV=production`.
2. `.env`: `ENV=production`, a random `SECRET_KEY` (32+ chars), a strong `POSTGRES_PASSWORD`, `FRONTEND_URL=https://your-domain`.
3. SMTP credentials (`MAIL_BACKEND=smtp`), otherwise verification and reset emails only go to the log.
4. ClamAV daemon reachable via `CLAMAV_HOST`/`CLAMAV_PORT` (Compose starts `clamav` and configures the API automatically). Production refuses to accept uploads if malware scanning is unavailable. Allow time for the first virus-signature database download.
5. Decide file storage: the default shared Docker volume works on one host; for multiple hosts use S3-compatible storage (`STORAGE_BACKEND=s3`, `pip install -r requirements-s3.txt`, private bucket).
6. Run **exactly one** `beat`. Run as many `worker`s as you need.
7. Backups: nightly `pg_dump` (or managed PITR) **and** the CV storage (volume snapshot or bucket versioning). Test a restore. Redis holds only queues/rate-limit counters and can be rebuilt.
8. Monitoring: `GET /health` (liveness), `GET /health/ready` (database + Redis, and ClamAV in production; 503 when degraded). Logs are one JSON object per line with request ids. Watch failed scan runs (`source_scan_runs`) and source status `error`.
9. Egress control for workers (see `SECURITY.md`).

## Hosting options and trade-offs (no paid infrastructure assumed)
| Option | Cost shape | Trade-off |
|---|---|---|
| Single VPS + `docker compose` (this repo) | One small server (≈2 GB RAM is enough to start) | Simplest and cheapest; you own backups, patching and uptime. |
| VPS for API/worker + managed Postgres | VPS + small DB plan | Removes the biggest data-loss risk (backups/PITR handled for you). |
| Platform services (Render, Fly.io, Railway, etc.) | Per-service pricing: web, worker, cron-less beat, Postgres, Redis | Less ops work; costs grow with 4 always-on processes; check that the platform can run a Celery beat singleton. |
| Kubernetes | Cluster cost + ops time | Worth it only when you need autoscaling workers; the services are already split for it. |

## Operations
- Migrations: `alembic upgrade head` (the compose `api` service runs it on start; for multiple API replicas run it as a one-off job instead).
- Scale scanning by adding workers (`-c` concurrency or more containers); each source is scanned by at most one worker at a time (row lock + active-run check).
- Plan limits live in the `plans` table (`limits` JSON). Edit rows to change them; there are no prices in the schema.
