"""Spread requests over time, so that we stay below a limit such as "5 requests per minute"."""

import threading
import time
from collections.abc import Callable


class Pacer:
    """Give every request its own start time. It is safe to share between threads."""

    def __init__(
        self,
        requests_per_minute: int,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._interval = 60 / requests_per_minute
        self._clock = clock
        self._sleep = sleep
        self._next_start = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            now = self._clock()
            start = max(now, self._next_start)
            self._next_start = start + self._interval
        # Sleep outside the lock, so that other threads can already take their own start time.
        if start > now:
            self._sleep(start - now)
