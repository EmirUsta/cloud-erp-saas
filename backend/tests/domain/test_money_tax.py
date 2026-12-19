from __future__ import annotations

from decimal import Decimal as D

import pytest

from app.domain.money import round_amount, round_unit_price, to_decimal
from app.domain.tax import DiscountType, LineInput, compute_document, compute_line


def line(q, p, rate, dt=DiscountType.NONE, dv="0", wh=None):
    return compute_line(LineInput(D(str(q)), D(str(p)), D(str(rate)), dt, D(str(dv)), wh))


@pytest.mark.parametrize(
    "raw,expected",
    [("0.005", "0.01"), ("0.004", "0.00"), ("1.005", "1.01"), ("2.675", "2.68"), ("-0.005", "-0.01")],
)
def test_round_amount_half_up(raw, expected):
    assert round_amount(D(raw)) == D(expected)


def test_round_unit_price_four_digits():
    assert round_unit_price(D("1.23455")) == D("1.2346")
    assert round_unit_price(D("1.23454")) == D("1.2345")


def test_float_rejected():
    with pytest.raises(TypeError):
        to_decimal(0.1)


@pytest.mark.parametrize(
    "price,kdv",
    [("0.01", "0.00"), ("0.03", "0.01"), ("0.02", "0.00"), ("0.07", "0.01"), ("0.08", "0.02"), ("100.03", "20.01")],
)
def test_kdv_20_rounding_boundaries(price, kdv):
    assert line(1, price, 20).kdv == D(kdv)


@pytest.mark.parametrize("rate,expected", [(0, "0.00"), (1, "1.00"), (10, "10.00"), (20, "20.00")])
def test_all_rates(rate, expected):
    assert line(1, 100, rate).kdv == D(expected)


def test_invalid_rate():
    with pytest.raises(ValueError):
        line(1, 100, 18)


def test_percent_discount():
    t = line(3, "33.3333", 20, DiscountType.PERCENT, "10")
    assert t.gross == D("100.00")
    assert t.discount == D("10.00")
    assert t.taxable == D("90.00")
    assert t.kdv == D("18.00")
    assert t.total == D("108.00")


def test_amount_discount():
    t = line(2, 50, 10, DiscountType.AMOUNT, "0.01")
    assert t.taxable == D("99.99")
    assert t.kdv == D("10.00")


def test_discount_exceeding_line_rejected():
    with pytest.raises(ValueError):
        line(1, 10, 20, DiscountType.AMOUNT, "10.01")
    with pytest.raises(ValueError):
        line(1, 10, 20, DiscountType.PERCENT, "100.01")


@pytest.mark.parametrize(
    "ratio,wh",
    [((5, 10), "10.00"), ((9, 10), "18.00"), ((2, 10), "4.00"), ((7, 10), "14.00")],
)
def test_withholding(ratio, wh):
    t = line(1, 100, 20, wh=ratio)
    assert t.kdv == D("20.00")
    assert t.withholding_kdv == D(wh)
    assert t.payable_kdv == D("20.00") - D(wh)
    assert t.total == D("100.00") + t.payable_kdv


def test_withholding_rounding():
    t = line(1, "0.03", 20, wh=(5, 10))
    assert t.kdv == D("0.01")
    assert t.withholding_kdv == D("0.01")


def test_invalid_withholding():
    with pytest.raises(ValueError):
        line(1, 100, 20, wh=(11, 10))


def test_multi_line_consistency():
    lines = [line(1, "0.03", 20) for _ in range(10)] + [line(3, "1.11", 10), line(7, "0.99", 1), line(2, "5", 0)]
    doc = compute_document(lines)
    assert doc.kdv == sum(l.kdv for l in lines)
    assert doc.taxable == sum(l.taxable for l in lines)
    assert doc.withholding_kdv == sum(l.withholding_kdv for l in lines)
    assert doc.grand_total == doc.taxable + doc.kdv - doc.withholding_kdv
    assert sum(t for _, t in doc.kdv_breakdown.values()) == doc.kdv
    assert sum(b for b, _ in doc.kdv_breakdown.values()) == doc.taxable
    assert doc.kdv_breakdown[D("20")][1] == D("0.10")


def test_document_with_withholding():
    lines = [line(1, 100, 20, wh=(5, 10)), line(1, 50, 20)]
    doc = compute_document(lines)
    assert doc.kdv == D("30.00")
    assert doc.withholding_kdv == D("10.00")
    assert doc.payable_kdv == D("20.00")
    assert doc.grand_total == D("170.00")
