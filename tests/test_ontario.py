from decimal import Decimal

import pytest

from fisca_free.jurisdictions import get
from fisca_free.jurisdictions.base import PluginError, ProvincialContext

ON = get("CA-ON")


def test_supported_years():
    assert ON.supported_years == (2024, 2025)
    with pytest.raises(PluginError):
        ON.income_tax(2023, Decimal("1000"))


def test_known_on_tax_2024():
    assert ON.income_tax(2024, Decimal("100000")) == Decimal("7040.71")


@pytest.mark.parametrize("year", [2024, 2025])
def test_top_rate_13_16(year):
    assert ON.income_tax(year, Decimal("300100")) - ON.income_tax(year, Decimal("300000")) == Decimal("13.16")


@pytest.mark.parametrize("basic,expected", [("5000", "0.00"), ("6000", "89.20"), ("10000", "1930.32")])
def test_surtax_2024(basic, expected):
    assert ON.surtax(2024, Decimal(basic)) == Decimal(expected)


def test_surtax_2025_thresholds():
    assert ON.surtax(2025, Decimal("5710")) == Decimal("0.00")
    assert ON.surtax(2025, Decimal("8307")) == Decimal("879.40")  # 2597 x 20% + 1000 x 36%


@pytest.mark.parametrize("income,premium", [
    ("15000", "0"), ("22000", "120.00"), ("30000", "300.00"), ("37000", "360.00"), ("40000", "450.00"),
    ("48300", "525.00"), ("60000", "600.00"), ("72300", "675.00"), ("150000", "750.00"),
    ("200300", "825.00"), ("300000", "900.00"),
])
def test_ontario_health_premium(income, premium):
    assert ON.health_premium(Decimal(income)) == Decimal(premium)


def test_hst_13():
    assert ON.sales_tax_info()["hst_rate"] == "0.13"


def test_provincial_summary_2024():
    ctx = ProvincialContext(tax_year=2024, net_business_income=Decimal("100000"), other_income=Decimal("0"),
                            payroll={}, federal_net_income=Decimal("100000"))
    s = ON.compute_provincial_tax(ctx)
    assert s.non_refundable_credits == Decimal("626.15")
    assert s.other["basic_ontario_tax"] == Decimal("6414.56")
    assert s.other["surtax"] == Decimal("172.11")
    assert s.contributions["ohp"] == Decimal("750.00")
    assert s.total == Decimal("6414.56") + Decimal("172.11") + Decimal("750.00")


def test_ontario_does_not_replace_cpp():
    assert ON.replaces_cpp is False
    assert ON.compute_payroll_contributions(2025, Decimal("50000")) == {}
