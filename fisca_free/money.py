"""Decimal-only money helpers. Floats are rejected everywhere."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

CENT = Decimal("0.01")
ZERO = Decimal("0")
RATE_Q = Decimal("0.0001")
# Amounts of 10**13 or more, or with more than 12 decimal places, are refused: no real
# amount needs them, and huge exponents would blow up memory when formatted.
MAX_INTEGER_DIGITS = 12
MAX_DECIMAL_PLACES = 12


class MoneyError(ValueError):
    """Raised when a value cannot be safely converted to Decimal."""


def D(value: Any) -> Decimal:
    """Convert ``value`` to Decimal. Floats are refused to avoid binary drift."""
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise MoneyError("non-finite decimal value")
        if value.adjusted() > MAX_INTEGER_DIGITS:
            raise MoneyError("amount out of range")
        return value
    if isinstance(value, bool):
        raise MoneyError("boolean is not a money amount")
    if isinstance(value, float):
        raise MoneyError("float values are not accepted; pass a string or Decimal")
    if isinstance(value, int):
        return _checked(Decimal(value))
    if value is None:
        raise MoneyError("missing amount")
    text = str(value).strip().replace(",", "").replace("$", "").replace(" ", "")
    if text.startswith("(") and text.endswith(")"):
        text = "-" + text[1:-1]
    if not text:
        raise MoneyError("empty amount")
    try:
        result = Decimal(text)
    except InvalidOperation as exc:
        raise MoneyError(f"invalid amount: {text[:20]!r}") from exc
    if not result.is_finite():
        raise MoneyError("non-finite amount")
    return _checked(result)


def _checked(result: Decimal) -> Decimal:
    if result.adjusted() > MAX_INTEGER_DIGITS or result.as_tuple().exponent < -MAX_DECIMAL_PLACES:
        raise MoneyError("amount out of range")
    return result


def money(value: Any) -> Decimal:
    """Round to cents using ROUND_HALF_UP."""
    return D(value).quantize(CENT, rounding=ROUND_HALF_UP)


def rate(value: Any) -> Decimal:
    """Round a rate to four decimals using ROUND_HALF_UP."""
    return D(value).quantize(RATE_Q, rounding=ROUND_HALF_UP)


def clamp(value: Decimal, low: Decimal = ZERO, high: Decimal | None = None) -> Decimal:
    if value < low:
        return low
    if high is not None and value > high:
        return high
    return value


def bracket_tax(income: Decimal, brackets: list[tuple[Decimal | None, Decimal]]) -> Decimal:
    """Progressive tax. ``brackets`` is a list of (upper_limit or None, rate)."""
    income = D(income)
    if income <= ZERO:
        return ZERO
    tax = ZERO
    lower = ZERO
    for upper, r in brackets:
        if upper is None or income <= upper:
            tax += (income - lower) * r
            return tax
        tax += (upper - lower) * r
        lower = upper
    return tax


def marginal_bracket_rate(income: Decimal, brackets: list[tuple[Decimal | None, Decimal]]) -> Decimal:
    for upper, r in brackets:
        if upper is None or income < upper:
            return r
    return brackets[-1][1]


def to_str(value: Decimal) -> str:
    return format(money(value), "f")
