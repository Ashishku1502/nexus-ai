from limiter import is_allowed


def test_under_limit_allowed():
    assert is_allowed(4, 5) is True


def test_at_limit_rejected():
    assert is_allowed(5, 5) is False


def test_over_limit_rejected():
    assert is_allowed(6, 5) is False
