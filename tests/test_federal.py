from decimal import Decimal

import pytest

from fisca_free.jurisdictions import get
from fisca_free.jurisdictions.base import PluginError
from fisca_free.jurisdictions.ca_federal import pension_contributions
from fisca_free.lawdata import load_law

FED = get("CA-FED")
LAW = load_law("ca_federal")
YEARS = list(range(2018, 2026))


@pytest.mark.parametrize("year", YEARS)
def test_first_bracket_exact(year):
    upper, r = LAW["years"][str(year)]["brackets"][0]
    assert FED.income_tax(year, Decimal(upper)) == (Decimal(upper) * Decimal(r)).quantize(Decimal("0.01"))


@pytest.mark.parametrize("year", YEARS)
def test_tax_is_monotonic_and_top_rate_33(year):
    low = FED.income_tax(year, Decimal("300000"))
    high = FED.income_tax(year, Decimal("300100"))
    assert high - low == Decimal("33.00")


@pytest.mark.parametrize("year,income,expected", [
    (2018, "50000", "7686.73"),
    (2024, "100000", "17427.32"),
    (2025, "100000", "17057.50"),
    (2025, "0", "0.00"),
])
def test_known_federal_tax(year, income, expected):
    assert FED.income_tax(year, Decimal(income)) == Decimal(expected)


def test_2025_lowest_rate_is_blended_14_5():
    assert FED.credit_rate(2025) == Decimal("0.145")
    assert FED.credit_rate(2024) == Decimal("0.15")


@pytest.mark.parametrize("year", [2018, 2019])
def test_bpa_flat_before_2020(year):
    y = LAW["years"][str(year)]
    assert FED.basic_personal_amount(year, Decimal("500000")) == Decimal(y["bpa_max"])


@pytest.mark.parametrize("year", range(2020, 2026))
def test_bpa_phase_out_endpoints(year):
    y = LAW["years"][str(year)]
    assert FED.basic_personal_amount(year, Decimal(y["bpa_from"])) == Decimal(y["bpa_max"])
    assert FED.basic_personal_amount(year, Decimal(y["bpa_to"])) == Decimal(y["bpa_min"])
    assert FED.basic_personal_amount(year, Decimal("1000000")) == Decimal(y["bpa_min"])


@pytest.mark.parametrize("year", range(2020, 2026))
def test_bpa_phase_out_midpoint_is_linear(year):
    y = LAW["years"][str(year)]
    mid = (Decimal(y["bpa_from"]) + Decimal(y["bpa_to"])) / 2
    expected = ((Decimal(y["bpa_max"]) + Decimal(y["bpa_min"])) / 2).quantize(Decimal("0.01"))
    assert FED.basic_personal_amount(year, mid) == expected


def test_bpa_2023_minimum_is_13520():
    # CRA 2023 Federal Worksheet 5000-D1, line 30000: base amount $13,520.00, supplement $1,480.00.
    # https://www.canada.ca/content/dam/cra-arc/formspubs/pbg/5000-d1/5000-d1-23e.pdf
    assert FED.basic_personal_amount(2023, Decimal("1000000")) == Decimal("13520")


def test_bpa_2024_known_value():
    assert FED.basic_personal_amount(2024, Decimal("200000")) == Decimal("15140.66")


@pytest.mark.parametrize("year,total", [
    (2018, "5187.60"), (2019, "5497.80"), (2023, "7508.90"), (2024, "8111.00"), (2025, "8860.20"),
])
def test_cpp_maximum_self_employed(year, total):
    c = FED.compute_payroll_contributions(year, Decimal("250000"))
    assert c["pension_total"] == Decimal(total)


def test_cpp_2024_split():
    c = FED.compute_payroll_contributions(2024, Decimal("100000"))
    assert c["pension_base"] == Decimal("6435.00")
    assert c["pension_first"] == Decimal("1300.00")
    assert c["pension_second"] == Decimal("376.00")
    assert c["pension_credit_base"] == Decimal("3217.50")  # line 31000
    assert c["pension_deduction"] == Decimal("4517.50")  # line 22200 (with CPP2 below)
    assert c["pension_second_deduction"] == Decimal("376.00")  # also line 22200 for self-employment
    parts = c["pension_credit_base"] + c["pension_deduction"] + c["pension_second_deduction"]
    assert parts == c["pension_total"]


def test_cpp_below_exemption_is_zero():
    c = FED.compute_payroll_contributions(2025, Decimal("3000"))
    assert c["pension_total"] == Decimal("0")


def test_cpp_negative_income_is_zero():
    c = FED.compute_payroll_contributions(2025, Decimal("-5000"))
    assert c["pension_total"] == Decimal("0")


def test_no_cpp2_before_2024():
    c = FED.compute_payroll_contributions(2023, Decimal("200000"))
    assert c["pension_second"] == Decimal("0")


def test_pension_contributions_helper_uses_table():
    table = {"ympe": "10000", "exemption": "0", "base_se": "0.1", "first_se": "0", "yampe": None,
             "second_se": None}
    assert pension_contributions(table, Decimal("5000"))["pension_total"] == Decimal("500.00")


def test_quebec_abatement_applied():
    payroll = FED.compute_payroll_contributions(2025, Decimal("0"))
    s = FED.compute_federal_tax(2025, Decimal("80000"), Decimal("80000"), payroll, quebec_resident=True)
    basic = s.other["basic_federal_tax"]
    assert s.other["quebec_abatement"] == (basic * Decimal("0.165")).quantize(Decimal("0.01"))
    assert s.income_tax == basic - s.other["quebec_abatement"]


def test_gst_rate():
    assert FED.sales_tax_info()["gst_rate"] == "0.05"


def test_unsupported_year():
    with pytest.raises(PluginError):
        FED.income_tax(2017, Decimal("1000"))
