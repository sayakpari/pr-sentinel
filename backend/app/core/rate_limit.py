"""Limit how often one visitor can start a review."""

import threading
import time
from collections import deque
from collections.abc import Callable

from app.core.errors import AppError


class TooManyRequestsError(AppError):
    code = "too_many_requests"
    http_status = 429


class RateLimiter:
    """Allow `limit` requests per visitor in any period of `window_seconds`.

    The counts are kept in memory, so a restart clears them and two servers would not share them.
    """

    def __init__(
        self,
        limit: int,
        window_seconds: float = 3600,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._limit = limit
        self._window = window_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._requests: dict[str, deque[float]] = {}

    def check(self, visitor: str) -> None:
        now = self._clock()
        with self._lock:
            self._forget_old(now)
            times = self._requests.setdefault(visitor, deque())
            if len(times) >= self._limit:
                raise TooManyRequestsError(
                    "You started too many reviews. Please try again later, or open an example."
                )
            times.append(now)

    def _forget_old(self, now: float) -> None:
        """Remove old entries of every visitor, so the memory use cannot grow for ever."""
        for visitor in list(self._requests):
            times = self._requests[visitor]
            while times and times[0] <= now - self._window:
                times.popleft()
            if not times:
                del self._requests[visitor]
