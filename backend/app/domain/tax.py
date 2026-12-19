from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Iterable

from app.domain.money import ZERO, round_amount, round_unit_price, to_decimal

ALLOWED_KDV_RATES = (Decimal("0"), Decimal("1"), Decimal("10"), Decimal("20"))
HUNDRED = Decimal("100")


class DiscountType(str, Enum):
    NONE = "NONE"
    PERCENT = "PERCENT"
    AMOUNT = "AMOUNT"


@dataclass(frozen=True)
class LineInput:
    quantity: Decimal
    unit_price: Decimal
    kdv_rate: Decimal
    discount_type: DiscountType = DiscountType.NONE
    discount_value: Decimal = ZERO
    withholding: tuple[int, int] | None = None


@dataclass(frozen=True)
class LineTotals:
    unit_price: Decimal
    gross: Decimal
    discount: Decimal
    taxable: Decimal
    kdv_rate: Decimal
    kdv: Decimal
    withholding_kdv: Decimal
    payable_kdv: Decimal
    total: Decimal


@dataclass(frozen=True)
class DocumentTotals:
    gross: Decimal
    discount: Decimal
    taxable: Decimal
    kdv: Decimal
    withholding_kdv: Decimal
    payable_kdv: Decimal
    grand_total: Decimal
    kdv_breakdown: dict[Decimal, tuple[Decimal, Decimal]]


def validate_kdv_rate(rate: Decimal) -> Decimal:
    rate = to_decimal(rate)
    if rate not in ALLOWED_KDV_RATES:
        raise ValueError(f"unsupported KDV rate: {rate}")
    return rate


def compute_line(line: LineInput) -> LineTotals:
    quantity = to_decimal(line.quantity)
    if quantity < 0:
        raise ValueError("quantity must not be negative")
    unit_price = round_unit_price(line.unit_price)
    if unit_price < 0:
        raise ValueError("unit price must not be negative")
    rate = validate_kdv_rate(line.kdv_rate)
    gross = round_amount(quantity * unit_price)

    discount_value = to_decimal(line.discount_value)
    if discount_value < 0:
        raise ValueError("discount must not be negative")
    if line.discount_type is DiscountType.PERCENT:
        if discount_value > HUNDRED:
            raise ValueError("discount percent exceeds 100")
        discount = round_amount(gross * discount_value / HUNDRED)
    elif line.discount_type is DiscountType.AMOUNT:
        discount = round_amount(discount_value)
    else:
        discount = ZERO
    if discount > gross:
        raise ValueError("discount exceeds line amount")

    taxable = gross - discount
    kdv = round_amount(taxable * rate / HUNDRED)
    withholding_kdv = ZERO
    if line.withholding is not None:
        num, den = line.withholding
        if den <= 0 or num < 0 or num > den:
            raise ValueError("invalid withholding ratio")
        withholding_kdv = round_amount(kdv * Decimal(num) / Decimal(den))
    payable = kdv - withholding_kdv
    return LineTotals(
        unit_price=unit_price,
        gross=gross,
        discount=discount,
        taxable=taxable,
        kdv_rate=rate,
        kdv=kdv,
        withholding_kdv=withholding_kdv,
        payable_kdv=payable,
        total=taxable + payable,
    )


def compute_document(lines: Iterable[LineTotals]) -> DocumentTotals:
    gross = discount = taxable = kdv = withholding = ZERO
    breakdown: dict[Decimal, tuple[Decimal, Decimal]] = {}
    for line in lines:
        gross += line.gross
        discount += line.discount
        taxable += line.taxable
        kdv += line.kdv
        withholding += line.withholding_kdv
        base, tax = breakdown.get(line.kdv_rate, (ZERO, ZERO))
        breakdown[line.kdv_rate] = (base + line.taxable, tax + line.kdv)
    payable = kdv - withholding
    return DocumentTotals(
        gross=gross,
        discount=discount,
        taxable=taxable,
        kdv=kdv,
        withholding_kdv=withholding,
        payable_kdv=payable,
        grand_total=taxable + payable,
        kdv_breakdown=breakdown,
    )
