"""Per-client request throttling for the public API."""
import time

REQUESTS_PER_MINUTE = 120
_WINDOW_SECONDS = 60


class RateLimiter:
    def __init__(self):
        self._hits: dict[str, list[float]] = {}

    def allow(self, client_id: str) -> bool:
        now = time.monotonic()
        hits = [t for t in self._hits.get(client_id, []) if now - t < _WINDOW_SECONDS]
        if len(hits) >= REQUESTS_PER_MINUTE:
            self._hits[client_id] = hits
            return False
        hits.append(now)
        self._hits[client_id] = hits
        return True
