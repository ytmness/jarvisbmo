from src.discounts import apply_discount


def test_apply_discount_ten_percent() -> None:
    assert apply_discount(100, 10) == 90.0
