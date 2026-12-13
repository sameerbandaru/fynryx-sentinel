from middleware.limits import RateLimiter


def test_rate_limiter_allows_within_limit_and_rejects_over():
    limiter = RateLimiter(limit=2, window_seconds=60)
    assert limiter.allow("user-1", now=0) is True
    assert limiter.allow("user-1", now=1) is True
    assert limiter.allow("user-1", now=2) is False


def test_rate_limiter_window_expires():
    limiter = RateLimiter(limit=1, window_seconds=10)
    assert limiter.allow("user-1", now=0) is True
    assert limiter.allow("user-1", now=11) is True
