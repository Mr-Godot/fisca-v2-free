"""Ontario reference plugin (ON428), tax years 2024 and 2025.

Figures come from ``fisca_free/data/laws/ca_on.json``. Ontario uses CPP,
so the federal pension engine applies; this plugin adds ON428 tax, the
two-tier surtax and the Ontario Health Premium.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from fisca_free.jurisdictions.base import JurisdictionPlugin, ProvincialContext
from fisca_free.lawdata import load_law, parse_brackets, year_table
from fisca_free.models import FormLineItem, JurisdictionSummary, ReviewFlag
from fisca_free.money import ZERO, D, bracket_tax, clamp, money


class OntarioPlugin(JurisdictionPlugin):
    code = "CA-ON"
    name = "Ontario (CRA ON428)"
    supported_years = (2024, 2025)

    def __init__(self) -> None:
        self.law = load_law("ca_on")
        self.hst_rate = D(self.law["sales_tax"]["hst_rate"])

    def year(self, tax_year: int) -> dict[str, Any]:
        self.check_year(tax_year)
        return year_table(self.law, tax_year)

    def income_tax(self, tax_year: int, taxable_income: Decimal) -> Decimal:
        return money(bracket_tax(taxable_income, parse_brackets(self.year(tax_year)["brackets"])))

    def surtax(self, tax_year: int, basic_ontario_tax: Decimal) -> Decimal:
        s = self.year(tax_year)["surtax"]
        basic = D(basic_ontario_tax)
        tier1 = clamp(basic - D(s["tier1_threshold"])) * D(s["tier1_rate"])
        tier2 = clamp(basic - D(s["tier2_threshold"])) * D(s["tier2_rate"])
        return money(tier1 + tier2)

    def health_premium(self, taxable_income: Decimal) -> Decimal:
        income = D(taxable_income)
        for tier in self.law["ohp_tiers"]:
            lower = D(tier["from"])
            upper = None if tier["to"] is None else D(tier["to"])
            if income > lower and (upper is None or income <= upper):
                amount = D(tier["base"]) + (income - lower) * D(tier["rate"])
                return money(min(amount, D(tier["cap"])))
        return ZERO

    def sales_tax_info(self) -> dict[str, Any]:
        st = self.law["sales_tax"]
        return {"type": st["type"], "hst_rate": st["hst_rate"], "combined_rate": st["combined_rate"],
                "return_form": "GST34"}

    def compute_provincial_tax(self, ctx: ProvincialContext) -> JurisdictionSummary:
        y = ctx.tax_year
        taxable = clamp(ctx.federal_net_income)
        tax = self.income_tax(y, taxable)
        bpa = D(self.year(y)["bpa"])
        cpp_credit_amount = ctx.payroll.get("pension_credit_base", ZERO)
        credits = money((bpa + cpp_credit_amount) * D(self.year(y)["credit_rate"]))
        basic = clamp(tax - credits)
        surtax = self.surtax(y, basic)
        ohp = self.health_premium(taxable)
        summary = JurisdictionSummary(code=self.code, name=self.name, taxable_income=taxable,
                                      tax_before_credits=tax, non_refundable_credits=credits,
                                      income_tax=basic + surtax)
        summary.contributions = {"ohp": ohp}
        summary.other = {"bpa": bpa, "basic_ontario_tax": basic, "surtax": surtax,
                         "cpp_credit_amount": cpp_credit_amount}
        summary.total = summary.income_tax + ohp
        ctx.flags.append(ReviewFlag(
            "info", "on_reduction_not_modeled",
            "Ontario tax reduction (ON428 Part B) and LIFT credit are not modeled; low-income "
            "filers may owe less than estimated."))
        return summary

    def form_codes(self) -> list[str]:
        return ["ON428"]

    def form_lines(self, summary: JurisdictionSummary) -> list[FormLineItem]:
        src = "CRA ON428 (5006-C)"
        o = summary.other
        return [
            FormLineItem("ON428", "58040", "Ontario basic personal amount", o.get("bpa", ZERO), src),
            FormLineItem("ON428", "58280", "CPP contributions on self-employment income (credit amount)",
                         o.get("cpp_credit_amount", ZERO), src),
            FormLineItem("ON428", "TAX_ON_INCOME", "Ontario tax on taxable income", summary.tax_before_credits,
                         src),
            FormLineItem("ON428", "BASIC", "Basic Ontario tax after credits", o.get("basic_ontario_tax", ZERO),
                         src),
            FormLineItem("ON428", "61_63", "Ontario surtax", o.get("surtax", ZERO), src),
            FormLineItem("ON428", "OHP", "Ontario Health Premium", summary.contributions.get("ohp", ZERO),
                         "Ontario Health Premium (ON428 Part C)"),
        ]

    def sources(self) -> dict[str, str]:
        return dict(self.law.get("sources", {}))
