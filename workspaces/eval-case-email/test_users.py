from users import find_user


def test_exact_match():
    assert find_user("alice@example.com") == {"role": "admin"}


def test_case_and_whitespace_insensitive():
    assert find_user("  Alice@Example.COM ") == {"role": "admin"}


def test_missing_user():
    assert find_user("nobody@example.com") is None
