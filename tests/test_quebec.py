from decimal import Decimal

import pytest

from fisca_free.jurisdictions import get
from fisca_free.jurisdictions.base import BusinessFigures, ProvincialContext
from fisca_free.lawdata import load_law
from fisca_free.models import HomeOfficeInput

QC = get("CA-QC")
LAW = load_law("ca_qc")


@pytest.mark.parametrize("year", range(2018, 2026))
def test_first_bracket(year):
    upper, r = LAW["years"][str(year)]["brackets"][0]
    assert QC.income_tax(year, Decimal(upper)) == (Decimal(upper) * Decimal(r)).quantize(Decimal("0.01"))


@pytest.mark.parametrize("year", range(2018, 2026))
def test_top_rate_25_75(year):
    assert QC.income_tax(year, Decimal("300100")) - QC.income_tax(year, Decimal("300000")) == Decimal("25.75")


def test_known_qc_tax_2024():
    # 51780 x 14% + (100000 - 51780) x 19%
    assert QC.income_tax(2024, Decimal("100000")) == Decimal("16411.00")


@pytest.mark.parametrize("year,total", [(2018, "5659.20"), (2024, "8696.00"), (2025, "9470.40")])
def test_qpp_maximum(year, total):
    assert QC.compute_payroll_contributions(year, Decimal("250000"))["pension_total"] == Decimal(total)


def test_qpp_rate_higher_than_cpp():
    fed = get("CA-FED").compute_payroll_contributions(2025, Decimal("60000"))
    qc = QC.compute_payroll_contributions(2025, Decimal("60000"))
    assert qc["pension_total"] > fed["pension_total"]


def test_qpp_split_2025():
    c = QC.compute_payroll_contributions(2025, Decimal("50000"))
    assert c["pension_base"] == Decimal("5022.00")
    assert c["pension_credit_base"] == Decimal("2511.00")
    assert c["pension_deduction"] == Decimal("3441.00")


def test_qpip_minimum_threshold():
    assert QC.qpip(2025, Decimal("1999.99"))["qpip_premium"] == Decimal("0")
    assert QC.qpip(2025, Decimal("2000"))["qpip_premium"] == Decimal("17.56")


def test_qpip_capped_at_max_insurable():
    q = QC.qpip(2024, Decimal("500000"))
    assert q["qpip_premium"] == Decimal("825.32")
    assert q["qpip_deduction"] == Decimal("360.96")
    assert q["qpip_credit_base"] == Decimal("464.36")


@pytest.mark.parametrize("income,expected", [
    ("17000", "0"), ("20000", "23.70"), ("40000", "150.00"), ("100000", "536.85"), ("200000", "1000.00"),
])
def test_health_services_fund_2024(income, expected):
    assert QC.health_services_fund(2024, Decimal(income)) == Decimal(expected)


@pytest.mark.parametrize("income,expected", [("10000", "600.00"), ("50000", "1380.00"), ("0", "0.00")])
def test_workers_deduction_2024(income, expected):
    assert QC.workers_deduction(2024, Decimal(income)) == Decimal(expected)


@pytest.mark.parametrize("sales,ceiling", [
    ("30000", "600.00"), ("32500", "650.00"), ("40000", "650"), ("52000", "650.00"), ("80000", "1000.00"),
])
def test_meals_ceiling(sales, ceiling):
    assert QC.meals_ceiling(Decimal(sales)) == Decimal(ceiling)


def test_meals_lesser_of_50_percent_and_cap():
    assert QC.meals_deduction(Decimal("2000"), Decimal("40000")) == Decimal("650")
    assert QC.meals_deduction(Decimal("1000"), Decimal("40000")) == Decimal("500.00")


def test_business_adjustments_meals_and_home():
    hoi = HomeOfficeInput(business_share=Decimal("0.10"), heating=Decimal("2000"), electricity=Decimal("1000"),
                          rent=Decimal("12000"))
    fig = BusinessFigures(gross_sales=Decimal("40000"), meals_total=Decimal("2000"),
                          meals_federal_deduction=Decimal("1000.00"), home_office=hoi,
                          home_office_federal_deduction=Decimal("1500.00"),
                          net_business_income_federal=Decimal("20000"))
    adj = QC.business_expense_adjustments(2025, fig)
    assert adj["tp80_meals"] == Decimal("350.00")
    assert adj["tp80_home_office"] == Decimal("600.00")  # 1500 federal vs 300 + 600 Quebec


def test_provincial_tax_composition():
    payroll = QC.compute_payroll_contributions(2025, Decimal("60000"))
    ctx = ProvincialContext(tax_year=2025, net_business_income=Decimal("60000"), other_income=Decimal("0"),
                            payroll=payroll, federal_net_income=Decimal("55000"))
    s = QC.compute_provincial_tax(ctx)
    assert s.deductions["line_201_workers"] == Decimal("1420.00")
    assert s.total == s.income_tax + s.contributions["qpp"] + s.contributions["qpip"] + s.contributions["hsf"]
    assert any(f.code == "qc_credits_not_modeled" for f in ctx.flags)


def test_sales_tax_info():
    info = QC.sales_tax_info()
    assert info["qst_rate"] == "0.09975"
    assert info["gst_rate"] == "0.05"
    assert info["return_form"] == "FPZ-500"


def test_abatement_rate():
    assert QC.federal_abatement_rate == Decimal("0.165")
    assert QC.replaces_cpp is True


def test_hsf_flag_when_other_income_present():
    flags = []
    ctx = ProvincialContext(tax_year=2025, net_business_income=Decimal("50000"), other_income=Decimal("20000"),
                            payroll={}, federal_net_income=Decimal("70000"), flags=flags)
    QC.compute_provincial_tax(ctx)
    hit = [f for f in flags if f.code == "qc_hsf_employment_income"]
    assert hit and hit[0].severity == "info"


def test_no_hsf_flag_without_other_income():
    flags = []
    ctx = ProvincialContext(tax_year=2025, net_business_income=Decimal("50000"), other_income=Decimal("0"),
                            payroll={}, federal_net_income=Decimal("50000"), flags=flags)
    QC.compute_provincial_tax(ctx)
    assert not any(f.code == "qc_hsf_employment_income" for f in flags)
