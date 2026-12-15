import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from .config import settings
from .db import SessionLocal
from .errors import install_error_handlers
from .services import usage

class JsonFormatter(logging.Formatter):
    def format(self, r):
        d = {"ts": self.formatTime(r), "level": r.levelname, "logger": r.name, "msg": r.getMessage()}
        for k in ("request_id", "path", "status", "ms", "user_id"):
            if hasattr(r, k): d[k] = getattr(r, k)
        if r.exc_info: d["exc"] = self.formatException(r.exc_info)
        return json.dumps(d)

def setup_logging():
    h = logging.StreamHandler(); h.setFormatter(JsonFormatter())
    root = logging.getLogger(); root.handlers = [h]; root.setLevel(logging.INFO)
    for noisy in ("httpx", "httpcore"):  # request URLs can contain secrets (e.g. Telegram bot tokens)
        logging.getLogger(noisy).setLevel(logging.WARNING)

@asynccontextmanager
async def lifespan(app: FastAPI):
    from .config import DEV_SECRET
    if settings.secret_key == DEV_SECRET:
        logging.getLogger("app").warning("SECRET_KEY is the insecure development default. Never run like this in production.")
    with SessionLocal() as db:
        try:
            usage.ensure_default_plans(db); db.commit()
        except Exception:
            logging.getLogger("app").exception("could not seed default plans (is the database migrated?)")
    yield

def create_app() -> FastAPI:
    setup_logging()
    app = FastAPI(title="Job Findr API", version="1.0.0", lifespan=lifespan,
                  docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
    install_error_handlers(app)
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_credentials=True,
                       allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"], allow_headers=["Authorization", "Content-Type"])

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request.state.request_id = request.headers.get("x-request-id", uuid.uuid4().hex)[:64]
        start = time.perf_counter()
        response = await call_next(request)
        response.headers.update({"X-Request-ID": request.state.request_id, "X-Content-Type-Options": "nosniff",
                                 "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
                                 "Cache-Control": "no-store" if request.url.path.startswith("/api") else "public, max-age=300"})
        logging.getLogger("app.access").info("request", extra={"request_id": request.state.request_id, "path": request.url.path,
                                                                 "status": response.status_code, "ms": round((time.perf_counter() - start) * 1000)})
        return response

    from .api import router as api_router
    app.include_router(api_router, prefix="/api")

    @app.get("/health", tags=["health"])
    def health():
        return {"status": "ok"}

    @app.get("/health/ready", tags=["health"])
    def ready():
        checks = {}
        try:
            with SessionLocal() as db: db.execute(text("select 1"))
            checks["database"] = "ok"
        except Exception: checks["database"] = "unavailable"
        try:
            import redis
            redis.Redis.from_url(settings.redis_url, socket_timeout=1).ping(); checks["redis"] = "ok"
        except Exception: checks["redis"] = "unavailable"
        if settings.env == "production":
            try:
                import socket
                with socket.create_connection((settings.clamav_host, settings.clamav_port), timeout=1):
                    checks["malware_scanner"] = "ok"
            except Exception:
                checks["malware_scanner"] = "unavailable"
        from fastapi.responses import JSONResponse
        return JSONResponse({"status": "ok" if all(v == "ok" for v in checks.values()) else "degraded", **checks},
                            status_code=200 if all(v == "ok" for v in checks.values()) else 503)
    return app

app = create_app()
