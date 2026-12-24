"""Quebec plugin (Revenu Quebec), tax years 2018 to 2025.

Figures come from ``fisca_free/data/laws/ca_qc.json``. Modeled: TP-1
brackets and basic personal amount, QPP / QPP2 on self-employment income,
QPIP (Schedule R), Health Services Fund (Schedule F), deduction for
workers (line 201), TP-80 meals ceiling and the 50% home-office limit.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from fisca_free.jurisdictions.base import BusinessFigures, JurisdictionPlugin, ProvincialContext
from fisca_free.jurisdictions.ca_federal import FEDERAL_MEALS_LIMIT, pension_contributions
from fisca_free.lawdata import load_law, parse_brackets, year_table
from fisca_free.models import FormLineItem, JurisdictionSummary, ReviewFlag
from fisca_free.money import ZERO, D, bracket_tax, clamp, money


class QuebecPlugin(JurisdictionPlugin):
    code = "CA-QC"
    name = "Quebec (Revenu Quebec)"
    supported_years = (2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025)
    replaces_cpp = True

    def __init__(self) -> None:
        self.law = load_law("ca_qc")
        self.federal_abatement_rate = D(self.law["federal_abatement_rate"])
        self.workers_rate = D(self.law["workers_deduction_rate"])
        self.qpip_min_income = D(self.law["qpip_min_income"])
        self.home_office_limit = D(self.law["tp80_home_office_limit_rate"])
        self.meals = {k: D(v) for k, v in self.law["tp80_meals_ceiling"].items()}

    def year(self, tax_year: int) -> dict[str, Any]:
        self.check_year(tax_year)
        return year_table(self.law, tax_year)

    # Building blocks ----------------------------------------------------
    def income_tax(self, tax_year: int, taxable_income: Decimal) -> Decimal:
        return money(bracket_tax(taxable_income, parse_brackets(self.year(tax_year)["brackets"])))

    def basic_personal_amount(self, tax_year: int) -> Decimal:
        return D(self.year(tax_year)["bpa"])

    def qpip(self, tax_year: int, se_income: Decimal) -> dict[str, Decimal]:
        table = self.year(tax_year)["qpip"]
        income = clamp(D(se_income))
        if income < self.qpip_min_income:
            return {"qpip_premium": ZERO, "qpip_deduction": ZERO, "qpip_credit_base": ZERO}
        premium = money(min(income, D(table["max_insurable"])) * D(table["rate"]))
        deduction = money(premium * D(table["deduction_share"]))
        return {"qpip_premium": premium, "qpip_deduction": deduction, "qpip_credit_base": premium - deduction}

    def health_services_fund(self, tax_year: int, income: Decimal) -> Decimal:
        """Schedule F two-tier contribution (1% above each threshold, capped)."""
        h = self.year(tax_year)["hsf"]
        first, second, r = D(h["first"]), D(h["second"]), D(h["rate"])
        income = D(income)
        if income <= first:
            return ZERO
        if income <= second:
            return money(min(D(h["low_max"]), (income - first) * r))
        return money(min(D(h["high_max"]), D(h["base"]) + (income - second) * r))

    def workers_deduction(self, tax_year: int, work_income: Decimal) -> Decimal:
        cap = D(self.year(tax_year)["workers_max"])
        return money(min(cap, clamp(D(work_income)) * self.workers_rate))

    def meals_ceiling(self, gross_sales: Decimal) -> Decimal:
        """IN-155-V annual ceiling on deductible meals based on sales."""
        sales = clamp(D(gross_sales))
        m = self.meals
        if sales <= m["low_to"]:
            return money(sales * m["low_rate"])
        if sales < m["high_from"]:
            return m["fixed"]
        return money(sales * m["high_rate"])

    def meals_deduction(self, meals_total: Decimal, gross_sales: Decimal) -> Decimal:
        return min(money(D(meals_total) * FEDERAL_MEALS_LIMIT), self.meals_ceiling(gross_sales))

    # Contract -----------------------------------------------------------
    def sales_tax_info(self) -> dict[str, Any]:
        st = self.law["sales_tax"]
        return {"type": st["type"], "gst_rate": st["gst_rate"], "qst_rate": st["qst_rate"],
                "combined_rate": st["combined_rate"], "return_form": "FPZ-500"}

    def compute_payroll_contributions(self, tax_year: int, self_employment_income: Decimal) -> dict[str, Decimal]:
        result = pension_contributions(self.year(tax_year)["qpp"], self_employment_income)
        result.update(self.qpip(tax_year, self_employment_income))
        return result

    def business_expense_adjustments(self, tax_year: int, figures: BusinessFigures) -> dict[str, Decimal]:
        from fisca_free.engine.home_office import compute_home_office

        self.check_year(tax_year)
        adjustments: dict[str, Decimal] = {}
        qc_meals = self.meals_deduction(figures.meals_total, figures.gross_sales)
        adjustments["tp80_meals"] = figures.meals_federal_deduction - qc_meals
        if figures.home_office is not None:
            income_before_home = (figures.net_business_income_federal + figures.home_office_federal_deduction
                                  + adjustments["tp80_meals"])
            qc_home = compute_home_office(figures.home_office, income_before_home,
                                          quebec_limit=self.home_office_limit)["quebec"]["deductible"]
            adjustments["tp80_home_office"] = figures.home_office_federal_deduction - qc_home
        return adjustments

    def compute_provincial_tax(self, ctx: ProvincialContext) -> JurisdictionSummary:
        y = ctx.tax_year
        p = ctx.payroll
        total_income = money(ctx.net_business_income + ctx.other_income)
        workers = self.workers_deduction(y, ctx.net_business_income)
        line_248 = (p.get("pension_deduction", ZERO) + p.get("pension_second_deduction", ZERO)
                    + p.get("qpip_deduction", ZERO))
        net_income = clamp(total_income - workers - line_248)
        tax = self.income_tax(y, net_income)
        bpa = self.basic_personal_amount(y)
        credits = money(bpa * D(self.year(y)["credit_rate"]))
        income_tax = clamp(tax - credits)
        # Schedule F (TP-1.D.F-V) line 70: income minus the Schedule R line 26 and Schedule U / LE-35 deductions.
        hsf = self.health_services_fund(y, total_income - line_248)
        summary = JurisdictionSummary(code=self.code, name=self.name, taxable_income=net_income,
                                      tax_before_credits=tax, non_refundable_credits=credits,
                                      income_tax=income_tax)
        summary.deductions = {"line_201_workers": workers, "line_248_qpp_qpip": line_248}
        summary.contributions = {
            "qpp": p.get("pension_total", ZERO),
            "qpip": p.get("qpip_premium", ZERO),
            "hsf": hsf,
        }
        summary.other = {"total_income": total_income, "net_income": net_income, "bpa": bpa}
        summary.total = income_tax + sum(summary.contributions.values(), ZERO)
        if ctx.other_income > ZERO:
            ctx.flags.append(ReviewFlag(
                "info", "qc_hsf_employment_income",
                "other income is included in the Health Services Fund (Schedule F) base; employment income "
                "is excluded from that base, and the line 201 deduction for workers also applies to "
                "employment income. Review both if other income includes a salary."))
        ctx.flags.append(ReviewFlag(
            "info", "qc_credits_not_modeled",
            "Quebec estimate includes only the basic personal amount credit; other TP-1 credits "
            "(for example the solidarity credit or Schedule B amounts) are not modeled."))
        return summary

    def form_codes(self) -> list[str]:
        return ["TP-1", "TP-80", "FPZ-500"]

    def form_lines(self, summary: JurisdictionSummary) -> list[FormLineItem]:
        src = "Revenu Quebec TP-1"
        o, d, c = summary.other, summary.deductions, summary.contributions
        return [
            FormLineItem("TP-1", "199", "Total income", o.get("total_income", ZERO), src),
            FormLineItem("TP-1", "201", "Deduction for workers", d.get("line_201_workers", ZERO), src),
            FormLineItem("TP-1", "248", "Deduction for QPP and QPIP self-employment contributions",
                         d.get("line_248_qpp_qpip", ZERO), src),
            FormLineItem("TP-1", "275", "Net income", o.get("net_income", ZERO), src),
            FormLineItem("TP-1", "299", "Taxable income", summary.taxable_income, src),
            FormLineItem("TP-1", "350", "Basic personal amount", o.get("bpa", ZERO), src),
            FormLineItem("TP-1", "439", "QPIP premium on self-employment income", c.get("qpip", ZERO),
                         "Revenu Quebec Schedule R"),
            FormLineItem("TP-1", "445", "QPP contribution on self-employment income", c.get("qpp", ZERO),
                         "Revenu Quebec Schedule U / LE-35"),
            FormLineItem("TP-1", "446", "Contribution to the Health Services Fund", c.get("hsf", ZERO),
                         "Revenu Quebec Schedule F"),
            FormLineItem("TP-1", "450", "Total income tax and contributions", summary.total, src),
        ]

    def sources(self) -> dict[str, str]:
        return dict(self.law.get("sources", {}))
