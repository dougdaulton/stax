from app.api.ratelimit import SlidingWindowLimiter


def test_sliding_window():
    now = [0.0]
    lim = SlidingWindowLimiter(2, 60, clock=lambda: now[0])
    assert lim.allow("a") and lim.allow("a") and not lim.allow("a")
    assert lim.allow("b")  # keys are separate
    now[0] = 61
    assert lim.allow("a")  # the window slid past the first two


def test_key_cap_drops_oldest():
    now = [0.0]
    lim = SlidingWindowLimiter(1, 60, clock=lambda: now[0], max_keys=2)
    for k in ("a", "b", "c"):
        now[0] += 1
        assert lim.allow(k)
    assert len(lim._hits) <= 2
