"""Discount calculator."""


def apply_discount(price: float, percent: float) -> float:
    """Return price after percentage discount.

    BUG (intentional for Phase 7 fixtures): subtracts percent instead of percent/100.
    """
    return price - percent
