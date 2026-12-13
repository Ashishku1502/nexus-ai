from pagination import paginate


def test_first_page():
    assert paginate([1, 2, 3, 4, 5], page=1, page_size=2) == [1, 2]


def test_second_page():
    assert paginate([1, 2, 3, 4, 5], page=2, page_size=2) == [3, 4]


def test_last_partial_page():
    assert paginate([1, 2, 3, 4, 5], page=3, page_size=2) == [5]
