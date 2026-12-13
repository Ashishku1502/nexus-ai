from stats import average


def test_average_values():
    assert average([10, 20, 30]) == 20.0


def test_average_empty_returns_zero():
    assert average([]) == 0.0
