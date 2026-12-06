"""Enkel minnebasert rate limiter (glidende vindu per nøkkel)."""

from __future__ import annotations

import threading
import time
from collections import deque


class SlidingWindowRateLimiter:
    def __init__(self, limit: int, window_seconds: float) -> None:
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, *, now: float | None = None) -> float | None:
        """Registrerer et treff. Returnerer None hvis tillatt, ellers sekunder til neste ledige plass."""
        t = time.monotonic() if now is None else now
        with self._lock:
            q = self._hits.setdefault(key, deque())
            while q and q[0] <= t - self.window:
                q.popleft()
            if len(q) >= self.limit:
                return max(0.0, q[0] + self.window - t)
            q.append(t)
            if len(self._hits) > 10_000:
                self._gc(t)
            return None

    def _gc(self, t: float) -> None:
        for k in [k for k, q in self._hits.items() if not q or q[-1] <= t - self.window]:
            del self._hits[k]
