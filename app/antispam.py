from collections import defaultdict, deque
import hashlib
import time

from fastapi import HTTPException, Request, status


class RateLimiter:
    """Rate limiter leggero in memoria per proteggere le segnalazioni senza login."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, max_requests: int, window_seconds: int, detail: str) -> None:
        now = time.monotonic()
        bucket = self._hits[key]
        cutoff = now - window_seconds
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=detail,
            )
        bucket.append(now)

    def reset(self) -> None:
        self._hits.clear()


rate_limiter = RateLimiter()


def get_reporter_hash(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    client_ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "unknown")
    user_agent = request.headers.get("user-agent", "")[:80]
    raw = f"tabacchio:{client_ip}:{user_agent}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def assert_honeypot_empty(website: str | None) -> None:
    if website and website.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Richiesta non valida.",
        )
