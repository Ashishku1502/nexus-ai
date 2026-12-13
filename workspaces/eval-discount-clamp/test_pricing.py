from pricing import apply_discount


def test_normal_discount():
    assert apply_discount(100.0, 25.0) == 75.0


def test_discount_exceeding_subtotal_clamps_to_zero():
    assert apply_discount(50.0, 80.0) == 0.0
