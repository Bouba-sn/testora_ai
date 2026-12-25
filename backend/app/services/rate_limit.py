"""Minimal in-memory sliding-window rate limiter (zero external dependencies)."""
import os
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import HTTPException, Request


_LOCK = threading.Lock()
_BUCKETS: Dict[str, Deque[float]] = defaultdict(deque)


def reset_rate_limits() -> None:
    with _LOCK:
        _BUCKETS.clear()


def _client_key(request: Request, scope: str) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    host = forwarded or (request.client.host if request.client else "unknown")
    return f"{scope}:{host}"


def enforce_rate_limit(request: Request, scope: str, max_requests: int, window_s: int = 60) -> None:
    if os.getenv("RATE_LIMIT_ENABLED", "true").strip().lower() not in {"1", "true", "yes", "on"}:
        return
    now = time.monotonic()
    cutoff = now - window_s
    key = _client_key(request, scope)
    with _LOCK:
        bucket = _BUCKETS[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= max_requests:
            raise HTTPException(
                429,
                "Trop de requêtes effectuées. Veuillez patienter quelques instants avant de réessayer.",
            )
        bucket.append(now)
