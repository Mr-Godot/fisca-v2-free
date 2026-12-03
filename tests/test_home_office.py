from decimal import Decimal

import pytest

from fisca_free.engine.home_office import compute_home_office
from fisca_free.models import HomeOfficeInput


def hoi():
    return HomeOfficeInput(business_share=Decimal("0.10"), heating=Decimal("2000"), electricity=Decimal("1000"),
                           rent=Decimal("12000"), insurance=Decimal("500"))


def test_federal_full_share():
    r = compute_home_office(hoi(), Decimal("50000"))
    assert r["federal"]["eligible"] == Decimal("1550.00")
    assert r["federal"]["deductible"] == Decimal("1550.00")


def test_quebec_50_percent_on_non_utilities():
    r = compute_home_office(hoi(), Decimal("50000"))
    assert r["quebec"]["utilities"] == Decimal("300.00")
    assert r["quebec"]["other"] == Decimal("625.00")
    assert r["quebec"]["deductible"] == Decimal("925.00")


def test_income_limit_and_carryforward():
    r = compute_home_office(hoi(), Decimal("1000"))
    assert r["federal"]["deductible"] == Decimal("1000")
    assert r["federal"]["carryforward"] == Decimal("550.00")
    assert r["quebec"]["deductible"] == Decimal("925.00")


def test_loss_means_no_deduction():
    r = compute_home_office(hoi(), Decimal("-500"))
    assert r["federal"]["deductible"] == Decimal("0")


def test_invalid_share():
    with pytest.raises(ValueError):
        compute_home_office(HomeOfficeInput(business_share=Decimal("2")), Decimal("100"))
