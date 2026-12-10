"""In-process sliding window. Production would put this in Redis; the contract is the same."""

from __future__ import annotations

import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, limit: int, window_seconds: int = 60) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, now: float | None = None) -> bool:
        """Count accepted calls only, so a burst of 429s does not grow the window."""
        if self.limit <= 0:
            return True
        moment = time.monotonic() if now is None else now
        bucket = self._hits[key]
        cutoff = moment - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.limit:
            return False
        bucket.append(moment)
        return True

    def reset(self) -> None:
        self._hits.clear()
