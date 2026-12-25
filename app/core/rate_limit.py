import time
from collections import defaultdict, deque


class RateLimiter:
    """Small in-memory sliding-window limiter.

    Fine for the single-worker deployment this app targets; move to a
    shared store if the app ever runs more than one process.
    """

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, limit: int, window_seconds: float) -> bool:
        now = time.monotonic()
        bucket = self._hits[key]
        while bucket and bucket[0] <= now - window_seconds:
            bucket.popleft()
        if len(bucket) >= limit:
            return False
        bucket.append(now)
        return True

    def reset(self) -> None:
        self._hits.clear()


limiter = RateLimiter()

# action -> (limit, window seconds), applied per client IP
LIMITS = {
    "create_room": (10, 60),
    "join": (20, 60),
    "rejoin": (10, 60),
    "websocket": (30, 60),
}
