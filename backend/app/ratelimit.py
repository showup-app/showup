"""Tiny in-memory rate limiter. Counts attempts per client IP."""

import time
from collections import defaultdict
from collections.abc import Callable

from fastapi import HTTPException, Request, status

hits: dict[str, list[float]] = defaultdict(list)


"""Following function is written with AI assistance"""


def rate_limit(name: str, limit: int, window: int) -> Callable[[Request], None]:
    """Allow `limit` requests per `window` seconds per IP, then answer 429."""

    def check(request: Request) -> None:
        key = f"{name}:{request.client.host if request.client else 'unknown'}"
        now = time.monotonic()
        recent = [t for t in hits[key] if now - t < window]
        if len(recent) >= limit:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Too many attempts. Try again later.",
                headers={"Retry-After": str(window)},
            )
        recent.append(now)
        hits[key] = recent

    return check
