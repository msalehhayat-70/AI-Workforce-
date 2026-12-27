from app.security.ratelimit import RateLimiter


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_allows_up_to_limit_then_blocks_with_retry_after():
    c = Clock(); rl = RateLimiter(c)
    ds = [rl.hit("k", 3, 60) for _ in range(5)]
    assert [d.allowed for d in ds] == [True, True, True, False, False]
    assert ds[3].retry_after == 60 and ds[3].remaining == 0 and ds[0].remaining == 2


def test_keys_are_independent():
    c = Clock(); rl = RateLimiter(c)
    for _ in range(3): rl.hit("a", 3, 60)
    assert rl.hit("a", 3, 60).allowed is False and rl.hit("b", 3, 60).allowed is True


def test_window_rolls_over_and_retry_after_is_honest():
    c = Clock(); rl = RateLimiter(c)
    for _ in range(3): rl.hit("k", 3, 60)
    d = rl.hit("k", 3, 60); c.t += d.retry_after
    c.t += 120
    assert rl.hit("k", 3, 60).allowed is True


def test_rejected_requests_do_not_extend_the_block():
    c = Clock(); rl = RateLimiter(c)
    for _ in range(3): rl.hit("k", 3, 60)
    for _ in range(500): assert rl.hit("k", 3, 60).allowed is False
    c.t += 121
    assert rl.hit("k", 3, 60).allowed is True


def test_sliding_window_does_not_allow_double_burst_at_boundary():
    c = Clock(); rl = RateLimiter(c)
    for _ in range(10): assert rl.hit("k", 10, 60).allowed
    c.t += 61  # nayi window ki shuruaat: pichli window ka wazan abhi bhi lagta hai
    allowed = sum(rl.hit("k", 10, 60).allowed for _ in range(10))
    assert allowed < 10


def test_steady_rate_below_limit_is_never_blocked():
    c = Clock(); rl = RateLimiter(c)
    for _ in range(600):
        assert rl.hit("k", 10, 60).allowed
        c.t += 7  # ~8.5 per minute


def test_memory_is_bounded_against_fake_keys():
    c = Clock(); rl = RateLimiter(c, max_keys=500)
    for i in range(20_000): rl.hit(f"ip-{i}", 5, 60)
    assert rl.size() <= 500


def test_expired_keys_are_dropped_first():
    c = Clock(); rl = RateLimiter(c, max_keys=100)
    for i in range(100): rl.hit(f"old-{i}", 5, 60)
    c.t += 500
    for i in range(50): rl.hit(f"new-{i}", 5, 60)
    for i in range(60): rl.hit(f"newer-{i}", 5, 60)
    assert rl.size() <= 100 and rl.hit("newer-59", 5, 60).remaining <= 3


def test_nonsense_limits_deny_instead_of_crash():
    rl = RateLimiter(Clock())
    assert rl.hit("k", 0, 60).allowed is False and rl.hit("k", 5, 0).allowed is False and rl.hit("k", -1, 60).allowed is False


def test_a_long_idle_gap_gives_a_fresh_window_not_a_bigger_burst():
    c = Clock(); rl = RateLimiter(c)
    for _ in range(10): assert rl.hit("k", 10, 60).allowed
    c.t += 200  # bohat der khamosh raha
    assert sum(rl.hit("k", 10, 60).allowed for _ in range(40)) == 10
