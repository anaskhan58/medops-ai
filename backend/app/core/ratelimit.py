"""In-process sliding-window rate limiting.

Limits are per process: with N API processes the effective limit is up to N times higher,
and counters reset on restart. That is acceptable for a single-instance deployment; a shared
store (e.g. Redis) becomes necessary only when the API runs as several instances - see
docs/SECURITY.md. Memory is bounded: each key keeps at most `limit` timestamps and idle keys
are swept.
"""

import math
import threading
import time
from collections import deque
from collections.abc import Callable

from app.core.errors import DomainError


class RateLimitedError(DomainError):
    status_code = 429

    def __init__(self, retry_after: int) -> None:
        super().__init__(f"too many requests; try again in {retry_after} s")
        self.retry_after = retry_after


class RateLimiter:
    def __init__(
        self, limit: int, window_seconds: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.limit = limit
        self.window = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._last_sweep = clock()

    def hit(self, key: str) -> None:
        """Record one request for `key`; raise RateLimitedError if over the limit."""
        now = self._clock()
        with self._lock:
            if now - self._last_sweep > self.window:
                self._sweep(now)
            q = self._hits.setdefault(key, deque())
            while q and now - q[0] >= self.window:
                q.popleft()
            if len(q) >= self.limit:
                raise RateLimitedError(max(1, math.ceil(self.window - (now - q[0]))))
            q.append(now)

    def _sweep(self, now: float) -> None:
        for key in [k for k, q in self._hits.items() if not q or now - q[-1] >= self.window]:
            del self._hits[key]
        self._last_sweep = now

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


_limiters: dict[str, RateLimiter] = {}


def limiter(name: str, limit: int, window_seconds: float = 60) -> RateLimiter:
    """Named process-wide limiter (created on first use)."""
    if name not in _limiters:
        _limiters[name] = RateLimiter(limit, window_seconds)
    return _limiters[name]


def reset_all() -> None:
    """Tests: start every test with empty counters."""
    for lim in _limiters.values():
        lim.reset()
