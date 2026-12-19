from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

AMOUNT_QUANT = Decimal("0.01")
UNIT_PRICE_QUANT = Decimal("0.0001")
ZERO = Decimal("0")


def to_decimal(value: Decimal | int | str) -> Decimal:
    if isinstance(value, float):
        raise TypeError("float is not allowed for monetary values")
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def round_amount(value: Decimal | int | str) -> Decimal:
    return to_decimal(value).quantize(AMOUNT_QUANT, rounding=ROUND_HALF_UP)


def round_unit_price(value: Decimal | int | str) -> Decimal:
    return to_decimal(value).quantize(UNIT_PRICE_QUANT, rounding=ROUND_HALF_UP)


def format_amount(value: Decimal) -> str:
    return format(round_amount(value), "f")


def format_unit_price(value: Decimal) -> str:
    return format(round_unit_price(value), "f")
