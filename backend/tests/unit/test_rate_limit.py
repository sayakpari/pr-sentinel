import pytest

from app.core.rate_limit import RateLimiter, TooManyRequestsError


def test_limit_per_visitor_and_window() -> None:
    now = [0.0]
    limiter = RateLimiter(2, window_seconds=60, clock=lambda: now[0])

    limiter.check("a")
    now[0] = 30
    limiter.check("a")
    limiter.check("b")  # another visitor has another count
    with pytest.raises(TooManyRequestsError):
        limiter.check("a")

    now[0] = 61  # the first request is now older than the window, the second is not
    limiter.check("a")
    with pytest.raises(TooManyRequestsError):
        limiter.check("a")


def test_old_visitors_are_forgotten() -> None:
    now = [0.0]
    limiter = RateLimiter(1, window_seconds=60, clock=lambda: now[0])
    for number in range(100):
        limiter.check(f"visitor-{number}")

    now[0] = 100
    limiter.check("new")

    assert list(limiter._requests) == ["new"]
