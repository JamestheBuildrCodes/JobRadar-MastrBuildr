"""End-to-end check against REAL services: API (uvicorn), Celery worker, Celery beat, Redis and PostgreSQL.
Usage:  python scripts/e2e_worker.py     (needs DATABASE_URL migrated and REDIS_URL reachable)"""
import os, signal, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
import httpx

API, FEED_PORT = "http://127.0.0.1:8765", 9100
HITS = {"flaky": 0}
JOB = "We are hiring a Senior Python Developer to join our team. Fully remote, full-time. Requirements: 5+ years of experience with Python and PostgreSQL. Apply now. Salary: $90,000 - $120,000 per year"
FEED = f'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title><item><title>Senior Python Developer at Acme</title><link>http://127.0.0.1:{FEED_PORT}/j/1</link><guid>1</guid><description>{JOB}</description></item></channel></rss>'

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path == "/flaky":
            HITS["flaky"] += 1
            if HITS["flaky"] <= 2:
                self.send_response(503); self.end_headers(); return
        if self.path in ("/feed", "/flaky", "/scheduled"):
            self.send_response(200); self.send_header("content-type", "application/rss+xml"); self.end_headers(); self.wfile.write(FEED.encode()); return
        self.send_response(404); self.end_headers()

def wait(fn, timeout, what):
    end = time.time() + timeout
    while time.time() < end:
        try:
            v = fn()
        except httpx.TransportError:  # server still starting
            v = None
        if v: return v
        time.sleep(1)
    raise SystemExit(f"TIMEOUT waiting for {what}")

def main():
    env = {**os.environ, "ALLOW_PRIVATE_FETCH": "true", "RATE_LIMIT_ENABLED": "false", "MAIL_BACKEND": "memory", "RETRY_BASE_SECONDS": "1", "FETCH_DELAY_SECONDS": "0",
           "STORAGE_LOCAL_PATH": "/tmp/jf-e2e", "SCAN_MIN_INTERVAL_MINUTES": "1", "CELERY_TASK_ALWAYS_EAGER": "false"}
    srv = HTTPServer(("127.0.0.1", FEED_PORT), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    procs = [subprocess.Popen(c, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) for c in (
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", "8765", "--log-level", "warning"],
        [sys.executable, "-m", "celery", "-A", "app.workers.celery_app.celery", "worker", "-Q", "critical,default,scan,ai", "-c", "2", "--loglevel=WARNING"],
        [sys.executable, "-m", "celery", "-A", "app.workers.celery_app.celery", "beat", "--loglevel=WARNING", "-s", "/tmp/jf-beat-schedule"])]
    try:
        wait(lambda: httpx.get(f"{API}/health/ready").status_code == 200, 40, "API ready (db + redis)")
        email = f"e2e{int(time.time())}@example.com"
        tok = httpx.post(f"{API}/api/auth/register", json={"email": email, "password": "correct horse battery", "full_name": "E2E User"}).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        c = httpx.Client(base_url=API, headers=h, timeout=30)
        c.put("/api/profile", json={"years_experience": 6, "seniority": "senior", "desired_roles": ["Python Developer"]})
        for s in ("Python", "PostgreSQL"): c.post("/api/profile/skills", json={"name": s})
        # 1) manual scan handled by a real worker
        sid = c.post("/api/sources", json={"kind": "rss", "name": "Manual", "location": f"http://127.0.0.1:{FEED_PORT}/feed"}).json()["id"]
        assert c.post(f"/api/sources/{sid}/scan").status_code == 202
        def settled():
            rs = c.get(f"/api/sources/{sid}/runs").json()
            return rs if rs and all(r["status"] in ("succeeded", "failed") for r in rs) else None
        runs = wait(settled, 30, "manual scan")
        assert all(r["status"] == "succeeded" for r in runs) and sum(r["jobs_linked"] for r in runs) == 1, runs  # created, or linked to an identical job from an earlier run
        m = c.get("/api/matches").json(); assert m["total"] == 1 and m["items"][0]["match"]["score"] >= 70, m
        print("OK worker scan -> job -> match:", m["items"][0]["match"]["score"], "%")
        # 2) retry with exponential backoff: two 503s then success
        fid = c.post("/api/sources", json={"kind": "rss", "name": "Flaky", "location": f"http://127.0.0.1:{FEED_PORT}/flaky"}).json()["id"]
        c.post(f"/api/sources/{fid}/scan")
        wait(lambda: any(r["status"] == "succeeded" for r in c.get(f"/api/sources/{fid}/runs").json()), 40, "retry to succeed")
        statuses = [r["status"] for r in c.get(f"/api/sources/{fid}/runs").json()]
        assert statuses.count("failed") == 2 and statuses.count("succeeded") == 1, statuses
        assert c.get(f"/api/sources/{fid}").json()["consecutive_failures"] == 0
        print("OK transient failures retried with backoff:", statuses)
        # 3) beat-driven scheduled scan (no manual trigger)
        bid = c.post("/api/sources", json={"kind": "rss", "name": "Scheduled", "location": f"http://127.0.0.1:{FEED_PORT}/scheduled"}).json()["id"]
        wait(lambda: any(r["status"] == "succeeded" for r in c.get(f"/api/sources/{bid}/runs").json()), 90, "beat to dispatch the scheduled scan")
        print("OK beat dispatched a scheduled scan")
        assert c.get("/api/jobs").json()["total"] == 1   # same job from three sources: still one record
        print("OK duplicate job from 3 sources stored once")
        print("E2E PASSED")
    finally:
        for p in procs: p.send_signal(signal.SIGTERM)
        for p in procs:
            try: p.wait(10)
            except subprocess.TimeoutExpired: p.kill()

if __name__ == "__main__":
    main()
