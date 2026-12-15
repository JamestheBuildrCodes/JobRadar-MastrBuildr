import logging
import time
from collections import defaultdict
from fastapi import Request
from .config import settings
from .errors import AppError

log = logging.getLogger("app.ratelimit")
_mem: dict[str, list[float]] = defaultdict(list)
_redis = None

def _client():
    global _redis
    if _redis is None:
        import redis
        _redis = redis.Redis.from_url(settings.redis_url, socket_timeout=0.5, socket_connect_timeout=0.5)
    return _redis

def hit(key: str, limit: int, window: int) -> bool:
    """Fixed-window counter. Uses Redis when reachable, otherwise a per-process fallback. Returns True if allowed."""
    try:
        r = _client()
        k = f"rl:{key}:{int(time.time() // window)}"
        pipe = r.pipeline()
        pipe.incr(k)
        pipe.expire(k, window + 1)
        return pipe.execute()[0] <= limit
    except Exception:
        log.warning("rate limiter falling back to in-memory counters")
        now = time.time()
        bucket = [t for t in _mem[key] if now - t < window]
        bucket.append(now)
        _mem[key] = bucket
        return len(bucket) <= limit

def limiter(name: str, limit: int, window: int = 60):
    async def dep(request: Request):
        if not settings.rate_limit_enabled:
            return
        ip = request.client.host if request.client else "unknown"
        if not hit(f"{name}:{ip}", limit, window):
            raise AppError(429, "rate_limited", "Too many requests. Please slow down and try again shortly.")
    return dep
