"""Federal Canada engine (CRA), tax years 2018 to 2025.

Statutory figures (brackets, BPA, CPP / CPP2) come from
``fisca_free/data/laws/ca_federal.json``; this module only applies them.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from fisca_free.jurisdictions.base import JurisdictionPlugin, ProvincialContext
from fisca_free.lawdata import load_law, opt_decimal, parse_brackets, year_table
from fisca_free.models import FormLineItem, JurisdictionSummary
from fisca_free.money import ZERO, D, bracket_tax, clamp, money

# Income Tax Act s. 67.1: 50% limit on meals and entertainment.
FEDERAL_MEALS_LIMIT = Decimal("0.50")


def pension_contributions(table: dict[str, Any], se_income: Decimal) -> dict[str, Decimal]:
    """Self-employed CPP or QPP contributions with the CRA Schedule 8 split.

    * base = (min(income, YMPE) - exemption) x base rate
    * first enhanced = same earnings x first additional rate
    * second (CPP2 / QPP2) = (min(income, YAMPE) - YMPE) x second rate

    Split: 50% of base is a non-refundable credit (line 31000); the other
    50% of base plus the first enhanced part (``pension_deduction``) and the
    second additional contribution (``pension_second_deduction``) are
    deductible together on T1 line 22200 for self-employment income.
    """
    income = clamp(D(se_income))
    ympe = D(table["ympe"])
    exemption = D(table["exemption"])
    earnings = clamp(min(income, ympe) - exemption)
    base = money(earnings * D(table["base_se"]))
    first = money(earnings * D(table.get("first_se") or "0"))
    second = ZERO
    yampe = opt_decimal(table.get("yampe"))
    second_rate = opt_decimal(table.get("second_se"))
    if yampe is not None and second_rate is not None:
        second = money(clamp(min(income, yampe) - ympe) * second_rate)
    half_base = money(base / 2)
    return {
        "pensionable_earnings": money(earnings),
        "pension_base": base,
        "pension_first": first,
        "pension_second": second,
        "pension_total": base + first + second,
        "pension_credit_base": half_base,
        "pension_deduction": (base - half_base) + first,
        "pension_second_deduction": second,
    }


class FederalPlugin(JurisdictionPlugin):
    code = "CA-FED"
    name = "Canada (Federal, CRA)"
    supported_years = (2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025)
    is_federal = True

    def __init__(self) -> None:
        self.law = load_law("ca_federal")
        self.gst_rate = D(self.law["gst_rate"])
        self.quebec_abatement_rate = D(self.law["quebec_abatement_rate"])

    # Tables -------------------------------------------------------------
    def year(self, tax_year: int) -> dict[str, Any]:
        self.check_year(tax_year)
        return year_table(self.law, tax_year)

    def brackets(self, tax_year: int) -> list[tuple[Decimal | None, Decimal]]:
        return parse_brackets(self.year(tax_year)["brackets"])

    def credit_rate(self, tax_year: int) -> Decimal:
        return D(self.year(tax_year)["credit_rate"])

    def basic_personal_amount(self, tax_year: int, net_income: Decimal) -> Decimal:
        """Federal BPA with the linear phase-out of Worksheet 5000-D1 (2020+)."""
        y = self.year(tax_year)
        bpa_max, bpa_min = D(y["bpa_max"]), D(y["bpa_min"])
        start, end = D(y["bpa_from"]), D(y["bpa_to"])
        income = D(net_income)
        if bpa_max == bpa_min or income <= start:
            return bpa_max
        if income >= end:
            return bpa_min
        reduction = (bpa_max - bpa_min) * (income - start) / (end - start)
        return money(bpa_max - reduction)

    def income_tax(self, tax_year: int, taxable_income: Decimal) -> Decimal:
        return money(bracket_tax(taxable_income, self.brackets(tax_year)))

    # Contract -----------------------------------------------------------
    def sales_tax_info(self) -> dict[str, Any]:
        return {"type": "GST", "gst_rate": format(self.gst_rate, "f"), "combined_rate": format(self.gst_rate, "f"),
                "return_form": "GST34"}

    def compute_payroll_contributions(self, tax_year: int, self_employment_income: Decimal) -> dict[str, Decimal]:
        contributions = pension_contributions(self.year(tax_year)["cpp"], self_employment_income)
        contributions.update({"qpip_premium": ZERO, "qpip_deduction": ZERO, "qpip_credit_base": ZERO})
        return contributions

    def compute_federal_tax(self, tax_year: int, taxable_income: Decimal, net_income: Decimal,
                            payroll: dict[str, Decimal], quebec_resident: bool) -> JurisdictionSummary:
        tax = self.income_tax(tax_year, taxable_income)
        bpa = self.basic_personal_amount(tax_year, net_income)
        credit_base = bpa + payroll.get("pension_credit_base", ZERO) + payroll.get("qpip_credit_base", ZERO)
        credits = money(credit_base * self.credit_rate(tax_year))
        basic = clamp(tax - credits)
        abatement = money(basic * self.quebec_abatement_rate) if quebec_resident else ZERO
        summary = JurisdictionSummary(code=self.code, name=self.name, taxable_income=money(taxable_income),
                                      tax_before_credits=tax, non_refundable_credits=credits)
        summary.other["bpa"] = bpa
        summary.other["basic_federal_tax"] = basic
        summary.other["quebec_abatement"] = abatement
        summary.income_tax = basic - abatement
        if not quebec_resident:
            summary.contributions["cpp"] = payroll.get("pension_total", ZERO)
        summary.total = summary.income_tax + sum(summary.contributions.values(), ZERO)
        return summary

    def compute_provincial_tax(self, ctx: ProvincialContext) -> JurisdictionSummary:
        # The federal engine is not provincial; this keeps the plugin contract
        # usable for "federal-only" summaries.
        return self.compute_federal_tax(ctx.tax_year, ctx.federal_net_income, ctx.federal_net_income,
                                        ctx.payroll, quebec_resident=False)

    def form_codes(self) -> list[str]:
        return ["T1", "T2125", "SCHEDULE-8", "GST34"]

    def form_lines(self, summary: JurisdictionSummary) -> list[FormLineItem]:
        src = "CRA T1"
        return [
            FormLineItem("T1", "26000", "Taxable income", summary.taxable_income, src),
            FormLineItem("T1", "30000", "Basic personal amount", summary.other.get("bpa", ZERO), src),
            FormLineItem("T1", "35000", "Total federal non-refundable tax credits",
                         summary.non_refundable_credits, src),
            FormLineItem("T1", "42000", "Net federal tax (before abatement)",
                         summary.other.get("basic_federal_tax", ZERO), src),
            FormLineItem("T1", "44000", "Refundable Quebec abatement (16.5%)",
                         summary.other.get("quebec_abatement", ZERO), src),
        ]

    def sources(self) -> dict[str, str]:
        return dict(self.law.get("sources", {}))
