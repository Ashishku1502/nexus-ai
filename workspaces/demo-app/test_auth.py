from auth import login


def test_valid_login():
    assert login("alice", "s3cret")


def test_wrong_password_with_same_prefix_is_rejected():
    assert not login("alice", "s3cXXX")
