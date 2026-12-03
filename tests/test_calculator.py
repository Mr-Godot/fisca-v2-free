from decimal import Decimal

import pytest

from fisca_free.engine.calculator import compute, summary_dict
from fisca_free.jurisdictions.base import PluginError
from fisca_free.models import CapitalAsset, HomeOfficeInput, TaxProfile

from .conftest import txn


def lines(result):
    return {(li.form, li.line): li.amount for li in result.form_lines}


def test_ontario_2025_full_estimate():
    r = compute(TaxProfile(jurisdiction="CA-ON", tax_year=2025), [txn("50000")])
    assert r.net_business_income == Decimal("50000.00")
    assert r.federal.contributions["cpp"] == Decimal("5533.50")
    assert r.net_income == Decimal("46768.25")
    assert r.federal.income_tax == Decimal("4108.94")
    assert r.provincial.other["basic_ontario_tax"] == Decimal("1601.84")
    assert r.provincial.contributions["ohp"] == Decimal("450.00")
    assert r.total_payable == Decimal("11694.28")


def test_federal_only_2018():
    r = compute(TaxProfile(jurisdiction="CA-FED", tax_year=2018), [txn("40000")])
    assert r.provincial is None
    assert r.federal.income_tax == Decimal("3686.63")
    assert r.total_payable == Decimal("7300.13")


def test_quebec_2025_full_estimate():
    txns = [txn("60000"), txn("1335", "software", receipt="R1"), txn("800", "meals", receipt="R2")]
    r = compute(TaxProfile(jurisdiction="CA-QC", tax_year=2025), txns)
    ln = lines(r)
    assert r.net_business_income == Decimal("58265.00")
    assert ln[("T1", "22200")] == Decimal("4052.61")
    assert ln[("T1", "22300")] == Decimal("223.74")
    assert r.net_income == Decimal("53988.65")
    assert r.federal.other["quebec_abatement"] == Decimal("828.15")
    assert r.federal.income_tax == Decimal("4190.95")
    assert r.provincial.income_tax == Decimal("4759.67")
    assert r.provincial.contributions == {"qpp": Decimal("7009.92"), "qpip": Decimal("511.57"),
                                         "hsf": Decimal("150.00")}
    assert "cpp" not in r.federal.contributions


def test_quebec_meals_cap_changes_provincial_income_only():
    txns = [txn("40000"), txn("4000", "meals")]
    r = compute(TaxProfile(jurisdiction="CA-QC", tax_year=2025), txns)
    ln = lines(r)
    assert ln[("T2125", "8523")] == Decimal("2000.00")
    assert ln[("TP-80", "218")] == Decimal("650.00")
    assert ln[("TP-80", "264")] == ln[("T2125", "9946")] + Decimal("1350.00")
    assert ("TP-80", "250") not in ln


def test_meals_50_percent_federal():
    r = compute(TaxProfile(jurisdiction="CA-ON", tax_year=2025), [txn("10000"), txn("1000", "meals")])
    assert r.net_business_income == Decimal("9500.00")


def test_unregistered_sales_tax_is_part_of_cost():
    r = compute(TaxProfile(jurisdiction="CA-ON", tax_year=2025),
                [txn("10000"), txn("100", "software", hst=Decimal("13"))])
    assert r.net_business_income == Decimal("9887.00")
    assert r.sales_tax["registered"] is False


def test_registered_hst_remittance():
    p = TaxProfile(jurisdiction="CA-ON", tax_year=2025, gst_hst_qst_registered=True)
    r = compute(p, [txn("10000", hst=Decimal("1300")), txn("1000", "software", hst=Decimal("130"))])
    assert r.sales_tax["form"] == "GST34"
    assert r.sales_tax["net_remittance"] == Decimal("1170.00")
    assert r.net_business_income == Decimal("9000.00")
    assert lines(r)[("GST34", "109")] == Decimal("1170.00")


def test_registered_quebec_fpz500_and_meals_itc_half():
    p = TaxProfile(jurisdiction="CA-QC", tax_year=2025, gst_hst_qst_registered=True)
    r = compute(p, [txn("10000", gst=Decimal("500"), qst=Decimal("997.50")),
                    txn("200", "meals", gst=Decimal("10"), qst=Decimal("19.95"))])
    st = r.sales_tax
    assert st["form"] == "FPZ-500"
    assert st["gst_hst_itc"] == Decimal("5.00")
    assert st["qst_itr"] == Decimal("9.98")
    assert st["net_remittance"] == Decimal("495.00") + Decimal("987.52")


def test_business_share_on_expenses():
    r = compute(TaxProfile(jurisdiction="CA-ON", tax_year=2025),
                [txn("10000"), txn("1000", "internet", business_share=Decimal("0.4"))])
    assert r.net_business_income == Decimal("9600.00")


def test_fx_conversion():
    r = compute(TaxProfile(jurisdiction="CA-ON", tax_year=2025),
                [txn("1000", currency="USD", fx_rate=Decimal("1.35"))])
    assert r.gross_business_income == Decimal("1350.00")


def test_cca_and_home_office_in_t2125():
    p = TaxProfile(jurisdiction="CA-QC", tax_year=2025, cca_enabled=True, home_office=True,
                   home_office_input=HomeOfficeInput(business_share=Decimal("0.1"), heating=Decimal("1000"),
                                                     rent=Decimal("10000")),
                   capital_assets=[CapitalAsset("Laptop", "50", cost=Decimal("2000"))])
    r = compute(p, [txn("30000")])
    ln = lines(r)
    assert ln[("T2125", "9936")] == Decimal("550.00")
    assert ln[("T2125", "9945")] == Decimal("1100.00")
    assert ln[("TP-80", "505_522")] == Decimal("500.00")
    assert r.net_business_income == Decimal("28350.00")
    assert ln[("T2125", "9369")] == Decimal("29450.00")  # before business-use-of-home
    assert ln[("T2125", "9946")] == Decimal("28350.00")  # after line 9945, flows to T1 13500
    assert ln[("T1", "13500")] == ln[("T2125", "9946")]
    assert ln[("TP-80", "264")] == Decimal("28850.00")


def test_cca_disabled_flag():
    p = TaxProfile(jurisdiction="CA-ON", tax_year=2025, capital_assets=[CapitalAsset("Desk", "8", Decimal("500"))])
    r = compute(p, [txn("1000")])
    assert any(f.code == "cca_disabled" for f in r.review_flags)
    assert r.cca_schedule == []


def test_small_supplier_flag():
    r = compute(TaxProfile(jurisdiction="CA-ON", tax_year=2025), [txn("31000")])
    assert any(f.code == "small_supplier_exceeded" for f in r.review_flags)


def test_business_loss_flag_and_zero_cpp():
    r = compute(TaxProfile(jurisdiction="CA-ON", tax_year=2025), [txn("1000"), txn("5000", "rent")])
    assert r.net_business_income == Decimal("-4000.00")
    assert r.total_contributions == Decimal("0")  # no CPP, no OHP at zero income
    assert any(f.code == "business_loss" for f in r.review_flags)


def test_effective_and_marginal_rates():
    r = compute(TaxProfile(jurisdiction="CA-ON", tax_year=2025), [txn("50000")])
    assert r.effective_rate == (r.total_payable / r.total_income).quantize(Decimal("0.0001"))
    assert Decimal("0.2") < r.marginal_rate < Decimal("0.5")


def test_balance_owing_with_instalments():
    p = TaxProfile(jurisdiction="CA-ON", tax_year=2025, instalments_paid=Decimal("1000"))
    r = compute(p, [txn("50000")])
    assert r.balance_owing == r.total_payable - Decimal("1000")


def test_other_income_taxed_without_cpp():
    p = TaxProfile(jurisdiction="CA-FED", tax_year=2025, filing_type="individual", other_income=Decimal("20000"))
    r = compute(p, [])
    assert r.total_contributions == Decimal("0")
    assert r.federal.tax_before_credits == Decimal("2900.00")


def test_form_line_coverage_qc():
    r = compute(TaxProfile(jurisdiction="CA-QC", tax_year=2025), [txn("50000")])
    forms = {li.form for li in r.form_lines}
    assert {"T1", "T2125", "SCHEDULE-8", "TP-1", "TP-80"} <= forms
    codes = {(li.form, li.line) for li in r.form_lines}
    assert ("T1", "44000") in codes and ("TP-1", "446") in codes and ("TP-1", "201") in codes


def test_form_line_coverage_on():
    r = compute(TaxProfile(jurisdiction="CA-ON", tax_year=2025), [txn("50000")])
    codes = {(li.form, li.line) for li in r.form_lines}
    assert {("ON428", "58040"), ("ON428", "61_63"), ("ON428", "OHP"), ("T1", "42100")} <= codes


def test_sources_and_disclaimer():
    r = compute(TaxProfile(jurisdiction="CA-QC", tax_year=2025), [txn("50000")])
    assert "federal_brackets" in r.sources and "ca-qc_hsf" in r.sources
    assert "NOT TAX ADVICE" in r.disclaimer


def test_unsupported_year_for_ontario():
    with pytest.raises(PluginError):
        compute(TaxProfile(jurisdiction="CA-ON", tax_year=2022), [txn("1000")])


def test_summary_dict_contains_totals():
    s = summary_dict(compute(TaxProfile(jurisdiction="CA-ON", tax_year=2025), [txn("50000")]))
    assert s["Total payable"] == Decimal("11694.28")
    assert all(isinstance(v, Decimal) for v in s.values())


def test_no_floats_anywhere_in_result():
    from fisca_free.models import to_jsonable

    r = compute(TaxProfile(jurisdiction="CA-QC", tax_year=2025), [txn("50000")])

    def walk(o):
        assert not isinstance(o, float)
        if isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(to_jsonable(r))
    from dataclasses import asdict

    walk(asdict(r))


def test_cpp2_deduction_goes_on_line_22200_not_22215():
    r = compute(TaxProfile(jurisdiction="CA-ON", tax_year=2025), [txn("90000")])
    ln = lines(r)
    assert ("T1", "22215") not in ln
    assert r.federal.deductions["22200"] == ln[("T1", "22200")]
    assert "22215" not in r.federal.deductions
    assert ln[("T1", "22200")] > Decimal("0")


def test_ontario_tax_line_label_is_not_age_amount():
    r = compute(TaxProfile(jurisdiction="CA-ON", tax_year=2025), [txn("60000")])
    ln = lines(r)
    assert ("ON428", "58080") not in ln
    assert ln[("ON428", "TAX_ON_INCOME")] == r.provincial.tax_before_credits
