"""Catalog helpers that depend on apply_discount."""

from src.discounts import apply_discount


def discounted_list_price(list_price: float, percent: float) -> float:
    return apply_discount(list_price, percent)
