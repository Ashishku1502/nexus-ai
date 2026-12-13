from tags import add_tag


def test_independent_calls():
    first = add_tag("a")
    second = add_tag("b")
    assert first == ["a"]
    assert second == ["b"]
