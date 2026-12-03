from decimal import Decimal

import pytest

from fisca_free.money import D, MoneyError, bracket_tax, clamp, money, rate


def test_float_rejected():
    with pytest.raises(MoneyError):
        D(0.1)


def test_bool_rejected():
    with pytest.raises(MoneyError):
        D(True)


@pytest.mark.parametrize("raw,expected", [
    ("1,234.50", Decimal("1234.50")), ("$99", Decimal("99")), ("(12.00)", Decimal("-12.00")), (7, Decimal("7")),
])
def test_parse_forms(raw, expected):
    assert D(raw) == expected


@pytest.mark.parametrize("raw", ["", "abc", "NaN", "Infinity", None])
def test_invalid_amounts(raw):
    with pytest.raises(MoneyError):
        D(raw)


def test_round_half_up():
    assert money("2.345") == Decimal("2.35")
    assert money("-2.345") == Decimal("-2.35")
    assert rate("0.12345") == Decimal("0.1235")


def test_bracket_tax_simple():
    brackets = [(Decimal("100"), Decimal("0.1")), (None, Decimal("0.2"))]
    assert bracket_tax(Decimal("150"), brackets) == Decimal("20.0")
    assert bracket_tax(Decimal("-5"), brackets) == Decimal("0")


def test_clamp():
    assert clamp(Decimal("-1")) == Decimal("0")
    assert clamp(Decimal("5"), high=Decimal("3")) == Decimal("3")
