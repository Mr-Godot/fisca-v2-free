"""Orchestrates the federal engine and the selected provincial plugin."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from fisca_free import DISCLAIMER_SHORT
from fisca_free.engine import cca as cca_engine
from fisca_free.engine.home_office import compute_home_office
from fisca_free.jurisdictions import base as registry
from fisca_free.jurisdictions.base import BusinessFigures, ProvincialContext
from fisca_free.jurisdictions.ca_federal import FEDERAL_MEALS_LIMIT, FederalPlugin
from fisca_free.models import (
    EXPENSE_CATEGORIES,
    FormLineItem,
    ReviewFlag,
    TaxComputationResult,
    TaxProfile,
    Transaction,
)
from fisca_free.money import ZERO, D, clamp, money, rate

# Excise Tax Act small supplier threshold (four consecutive quarters).
SMALL_SUPPLIER_THRESHOLD = Decimal("30000")
MARGINAL_STEP = Decimal("100")

T2125_LABELS = {
    "8521": "Advertising",
    "8523": "Meals and entertainment (deductible part)",
    "8690": "Insurance",
    "8810": "Office expenses",
    "8811": "Office stationery and supplies",
    "8860": "Legal, accounting and other professional fees",
    "8910": "Rent",
    "9220": "Utilities, telephone and internet",
    "9270": "Other expenses",
    "9281": "Motor vehicle expenses (business share)",
}


@dataclass
class BusinessTotals:
    gross_sales: Decimal = ZERO
    expenses_by_line: dict[str, Decimal] = field(default_factory=dict)
    meals_total: Decimal = ZERO
    gst_collected: Decimal = ZERO
    hst_collected: Decimal = ZERO
    qst_collected: Decimal = ZERO
    gst_itc: Decimal = ZERO
    hst_itc: Decimal = ZERO
    qst_itr: Decimal = ZERO
    vehicle_rows: int = 0

    @property
    def meals_federal(self) -> Decimal:
        return money(self.meals_total * FEDERAL_MEALS_LIMIT)

    @property
    def expenses_total(self) -> Decimal:
        return sum(self.expenses_by_line.values(), ZERO)


def aggregate(transactions: list[Transaction], registered: bool) -> BusinessTotals:
    t = BusinessTotals()
    for txn in transactions:
        fx = txn.fx_rate
        if txn.kind == "income":
            t.gross_sales += txn.amount * fx
            t.gst_collected += txn.gst * fx
            t.hst_collected += txn.hst * fx
            t.qst_collected += txn.qst * fx
            continue
        share = txn.business_share
        cost = txn.amount * fx
        if registered:
            # ETA s. 236 / QST equivalent: only 50% of the tax on meals is recoverable.
            recoverable = FEDERAL_MEALS_LIMIT if txn.category == "meals" else Decimal("1")
            t.gst_itc += txn.gst * fx * share * recoverable
            t.hst_itc += txn.hst * fx * share * recoverable
            t.qst_itr += txn.qst * fx * share * recoverable
            cost += txn.sales_tax_cad * (Decimal("1") - recoverable)
        else:
            cost += txn.sales_tax_cad  # unrecoverable sales tax is part of the cost
        business = cost * share
        if txn.category == "meals":
            t.meals_total += business
            continue
        if txn.category == "vehicle":
            t.vehicle_rows += 1
        line = EXPENSE_CATEGORIES.get(txn.category, "9270")
        t.expenses_by_line[line] = t.expenses_by_line.get(line, ZERO) + business
    t.gross_sales = money(t.gross_sales)
    t.meals_total = money(t.meals_total)
    t.expenses_by_line = {k: money(v) for k, v in sorted(t.expenses_by_line.items())}
    for name in ("gst_collected", "hst_collected", "qst_collected", "gst_itc", "hst_itc", "qst_itr"):
        setattr(t, name, money(getattr(t, name)))
    return t


def _plugins(profile: TaxProfile) -> tuple[FederalPlugin, registry.JurisdictionPlugin | None]:
    fed = registry.get("CA-FED")
    assert isinstance(fed, FederalPlugin)
    fed.check_year(profile.tax_year)
    code = (profile.jurisdiction or "CA-FED").upper()
    if code == "CA-FED":
        return fed, None
    prov = registry.get(code)
    prov.check_year(profile.tax_year)
    return fed, prov


def compute(profile: TaxProfile, transactions: list[Transaction],
            import_flags: list[ReviewFlag] | None = None, include_marginal: bool = True) -> TaxComputationResult:
    result = _compute(profile, transactions, list(import_flags or []), ZERO)
    if include_marginal:
        bumped = _compute(profile, transactions, [], MARGINAL_STEP)
        result.marginal_rate = rate((bumped.total_payable - result.total_payable) / MARGINAL_STEP)
    return result


def _compute(profile: TaxProfile, transactions: list[Transaction], flags: list[ReviewFlag],
             extra_income: Decimal) -> TaxComputationResult:
    year = int(profile.tax_year)
    fed, prov = _plugins(profile)
    registered = bool(profile.gst_hst_qst_registered)
    totals = aggregate(transactions, registered)
    gross = totals.gross_sales + extra_income

    # Capital cost allowance --------------------------------------------
    cca_rows: list[dict[str, Any]] = []
    if profile.capital_assets:
        if profile.cca_enabled:
            cca_rows = cca_engine.compute_schedule(year, profile.capital_assets, flags)
        else:
            flags.append(ReviewFlag("warning", "cca_disabled",
                                    "capital assets present but cca_enabled is false; no CCA claimed"))
    cca_claimed = cca_engine.total_claimed(cca_rows)
    recapture = cca_engine.total_recapture(cca_rows)

    # Federal T2125 -------------------------------------------------------
    income_before_home = gross + recapture - totals.expenses_total - totals.meals_federal - cca_claimed
    home: dict[str, Any] = {}
    home_fed = ZERO
    if profile.home_office and profile.home_office_input is not None:
        home = compute_home_office(profile.home_office_input, income_before_home)
        home_fed = home["federal"]["deductible"]
        if home["federal"]["carryforward"] > ZERO:
            flags.append(ReviewFlag("info", "home_office_carryforward",
                                    "home office expenses exceed business income; excess carries forward"))
    elif profile.home_office:
        flags.append(ReviewFlag("warning", "home_office_missing",
                                "home_office is enabled but no home office amounts were provided"))
    nbi_federal = money(income_before_home - home_fed)
    if totals.vehicle_rows and not profile.vehicle:
        flags.append(ReviewFlag("warning", "vehicle_disabled",
                                "vehicle expenses present while the profile has vehicle disabled; confirm logbook"))
    if nbi_federal < ZERO:
        flags.append(ReviewFlag("warning", "business_loss",
                                "business shows a net loss; confirm expenses and loss carry-over rules"))

    # Provincial business adjustments -------------------------------------
    adjustments: dict[str, Decimal] = {}
    if prov is not None:
        adjustments = prov.business_expense_adjustments(year, BusinessFigures(
            gross_sales=gross, meals_total=totals.meals_total, meals_federal_deduction=totals.meals_federal,
            home_office=profile.home_office_input if profile.home_office else None,
            home_office_federal_deduction=home_fed, net_business_income_federal=nbi_federal))
    nbi_provincial = money(nbi_federal + sum(adjustments.values(), ZERO))

    # Pension / parental insurance -----------------------------------------
    pension_plugin = prov if (prov is not None and prov.replaces_cpp) else fed
    pension_income = nbi_provincial if pension_plugin is prov else nbi_federal
    payroll = pension_plugin.compute_payroll_contributions(year, pension_income)
    for key in ("qpip_premium", "qpip_deduction", "qpip_credit_base"):
        payroll.setdefault(key, ZERO)

    # Federal T1 -----------------------------------------------------------
    other_income = money(profile.other_income)
    total_income = nbi_federal + other_income
    # T1 line 22200 takes every deductible self-employment CPP/QPP amount (half of
    # base, first enhanced, and CPP2/QPP2). Line 22215 is for T4 employment only.
    fed_deductions = {
        "22200": payroll["pension_deduction"] + payroll["pension_second_deduction"],
        "22300": payroll["qpip_deduction"],
    }
    net_income = clamp(total_income - sum(fed_deductions.values(), ZERO))
    taxable = net_income
    quebec_resident = prov is not None and prov.federal_abatement_rate > ZERO
    federal = fed.compute_federal_tax(year, taxable, net_income, payroll, quebec_resident)
    federal.deductions = dict(fed_deductions)
    if quebec_resident:
        federal.contributions = {}
        federal.total = federal.income_tax

    provincial = None
    if prov is not None:
        ctx = ProvincialContext(tax_year=year, net_business_income=nbi_provincial, other_income=other_income,
                                payroll=payroll, federal_net_income=net_income, flags=flags)
        provincial = prov.compute_provincial_tax(ctx)

    total_income_tax = federal.income_tax + (provincial.income_tax if provincial else ZERO)
    contributions = sum(federal.contributions.values(), ZERO)
    if provincial:
        contributions += sum(provincial.contributions.values(), ZERO)
    total_payable = total_income_tax + contributions
    instalments = money(profile.instalments_paid)
    effective = rate(total_payable / total_income) if total_income > ZERO else ZERO

    sales_tax = _sales_tax(profile, prov, totals, gross, flags)
    lines = _form_lines(profile, prov, totals, gross, cca_claimed, recapture, home, home_fed, nbi_federal,
                        nbi_provincial, adjustments, payroll, total_income, net_income, federal, provincial,
                        sales_tax)

    sources = {f"federal_{k}": v for k, v in fed.sources().items()}
    if prov is not None:
        sources.update({f"{prov.code.lower()}_{k}": v for k, v in prov.sources().items()})
    if cca_rows:
        sources["cca"] = cca_engine.cca_source()

    return TaxComputationResult(
        tax_year=year,
        jurisdiction=prov.code if prov else "CA-FED",
        gross_business_income=gross,
        net_business_income=nbi_federal,
        total_income=total_income,
        net_income=net_income,
        taxable_income=taxable,
        federal=federal,
        provincial=provincial,
        total_income_tax=total_income_tax,
        total_contributions=contributions,
        total_payable=total_payable,
        instalments_paid=instalments,
        balance_owing=total_payable - instalments,
        effective_rate=effective,
        marginal_rate=ZERO,
        sales_tax=sales_tax,
        form_lines=lines,
        review_flags=flags,
        cca_schedule=cca_rows,
        home_office=home,
        sources=sources,
        disclaimer=DISCLAIMER_SHORT,
    )


def _sales_tax(profile: TaxProfile, prov: registry.JurisdictionPlugin | None, t: BusinessTotals,
               gross: Decimal, flags: list[ReviewFlag]) -> dict[str, Any]:
    collected = t.gst_collected + t.hst_collected
    if not profile.gst_hst_qst_registered:
        if gross > SMALL_SUPPLIER_THRESHOLD:
            flags.append(ReviewFlag("warning", "small_supplier_exceeded",
                                    "sales exceed the $30,000 small supplier threshold; GST/HST (and QST) "
                                    "registration may be required"))
        if collected > ZERO or t.qst_collected > ZERO:
            flags.append(ReviewFlag("warning", "tax_collected_unregistered",
                                    "sales tax collected while the profile is not registered"))
        return {"registered": False, "form": "", "net_remittance": ZERO}
    itc = t.gst_itc + t.hst_itc
    form = "FPZ-500" if prov is not None and prov.code == "CA-QC" else "GST34"
    out: dict[str, Any] = {
        "registered": True,
        "form": form,
        "sales": gross,
        "gst_hst_collected": collected,
        "gst_hst_itc": itc,
        "gst_hst_net": collected - itc,
    }
    net = collected - itc
    if form == "FPZ-500":
        out.update({"qst_collected": t.qst_collected, "qst_itr": t.qst_itr,
                    "qst_net": t.qst_collected - t.qst_itr})
        net += t.qst_collected - t.qst_itr
    out["net_remittance"] = net
    return out


def _form_lines(profile, prov, t, gross, cca_claimed, recapture, home, home_fed, nbi_fed, nbi_prov,
                adjustments, payroll, total_income, net_income, federal, provincial,
                sales_tax) -> list[FormLineItem]:
    lines: list[FormLineItem] = []
    t2125 = "CRA T2125 / Guide T4002"
    lines.append(FormLineItem("T2125", "8000", "Adjusted gross sales", gross, t2125))
    if recapture > ZERO:
        lines.append(FormLineItem("T2125", "8230", "Other income (CCA recapture)", recapture, t2125))
    lines.append(FormLineItem("T2125", "8299", "Gross business income", gross + recapture, t2125))
    expense_lines = dict(t.expenses_by_line)
    if t.meals_total > ZERO:
        expense_lines["8523"] = t.meals_federal
    for line in sorted(expense_lines):
        lines.append(FormLineItem("T2125", line, T2125_LABELS.get(line, "Expenses"), expense_lines[line], t2125))
    if cca_claimed > ZERO:
        lines.append(FormLineItem("T2125", "9936", "Capital cost allowance (CCA)", cca_claimed, t2125))
    lines.append(FormLineItem("T2125", "9369", "Net income (loss) before business-use-of-home expenses",
                              nbi_fed + home_fed, t2125))
    if home_fed > ZERO:
        lines.append(FormLineItem("T2125", "9945", "Business-use-of-home expenses", home_fed, t2125))
    lines.append(FormLineItem("T2125", "9946", "Net income (loss)", nbi_fed, t2125))

    t1 = "CRA T1 General"
    lines.append(FormLineItem("T1", "13500", "Net business income", nbi_fed, t1))
    lines.append(FormLineItem("T1", "15000", "Total income", total_income, t1))
    plan = "QPP" if prov is not None and prov.replaces_cpp else "CPP"
    sched8 = "CRA Schedule 8"
    lines.append(FormLineItem("SCHEDULE-8", "TOTAL", f"Total {plan} contributions on self-employment",
                              payroll["pension_total"], sched8))
    lines.append(FormLineItem("SCHEDULE-8", "31000", f"Base {plan} contributions (credit amount)",
                              payroll["pension_credit_base"], sched8))
    lines.append(FormLineItem("T1", "22200",
                              f"Deduction for {plan} and {plan}2 contributions on self-employment income",
                              payroll["pension_deduction"] + payroll["pension_second_deduction"], sched8))
    if payroll["qpip_premium"] > ZERO:
        lines.append(FormLineItem("T1", "22300", "Deduction for QPIP premiums on self-employment income",
                                  payroll["qpip_deduction"], t1))
        lines.append(FormLineItem("T1", "31215", "QPIP premiums on self-employment income (credit amount)",
                                  payroll["qpip_credit_base"], t1))
    lines.append(FormLineItem("T1", "23600", "Net income", net_income, t1))
    lines.append(FormLineItem("T1", "31000", f"Base {plan} contributions through self-employment",
                              payroll["pension_credit_base"], t1))
    fed_plugin = registry.get("CA-FED")
    lines.extend(fed_plugin.form_lines(federal))
    if plan == "CPP":
        lines.append(FormLineItem("T1", "42100", "CPP contributions payable on self-employment",
                                  payroll["pension_total"], sched8))

    if sales_tax.get("registered"):
        form = sales_tax["form"]
        src = "Revenu Quebec FPZ-500" if form == "FPZ-500" else "CRA GST34"
        if form == "FPZ-500":
            lines += [
                FormLineItem(form, "101", "Total supplies (sales)", sales_tax["sales"], src),
                FormLineItem(form, "103", "GST/HST collected or collectible", sales_tax["gst_hst_collected"], src),
                FormLineItem(form, "106", "GST/HST input tax credits", sales_tax["gst_hst_itc"], src),
                FormLineItem(form, "109", "Net GST/HST", sales_tax["gst_hst_net"], src),
                FormLineItem(form, "203", "QST collected or collectible", sales_tax["qst_collected"], src),
                FormLineItem(form, "206", "QST input tax refunds", sales_tax["qst_itr"], src),
                FormLineItem(form, "209", "Net QST", sales_tax["qst_net"], src),
            ]
        else:
            lines += [
                FormLineItem(form, "101", "Sales and other revenue", sales_tax["sales"], src),
                FormLineItem(form, "105", "GST/HST collected or collectible", sales_tax["gst_hst_collected"], src),
                FormLineItem(form, "108", "Input tax credits", sales_tax["gst_hst_itc"], src),
                FormLineItem(form, "109", "Net tax", sales_tax["gst_hst_net"], src),
            ]

    if prov is not None and prov.code == "CA-QC":
        tp80 = "Revenu Quebec TP-80 / IN-155-V"
        qc_meals = t.meals_federal - adjustments.get("tp80_meals", ZERO)
        lines.append(FormLineItem("TP-80", "110", "Gross business income", gross + recapture, tp80))
        lines.append(FormLineItem("TP-80", "218", "Meals and entertainment (IN-155-V ceiling)", qc_meals, tp80))
        if cca_claimed > ZERO:
            lines.append(FormLineItem("TP-80", "240", "Capital cost allowance", cca_claimed, tp80))
        if home:
            q = home["quebec"]
            lines.append(FormLineItem("TP-80", "502", "Home office heating and lighting", q["utilities"], tp80))
            lines.append(FormLineItem("TP-80", "505_522", "Other home office expenses (50% limit)", q["other"],
                                      tp80))
        lines.append(FormLineItem("TP-80", "264", "Net business income", nbi_prov, tp80))
        lines.append(FormLineItem("TP-1", "164", "Business income", nbi_prov, "Revenu Quebec TP-1"))
    if prov is not None and provincial is not None:
        lines.extend(prov.form_lines(provincial))
    return [FormLineItem(li.form, li.line, li.label, money(li.amount), li.source) for li in lines]


def summary_dict(result: TaxComputationResult) -> dict[str, Decimal]:
    """Flat headline numbers used by the CLI and the workbook SUMMARY tab."""
    out = {
        "Gross business income": result.gross_business_income,
        "Net business income (T2125 9946)": result.net_business_income,
        "Total income (T1 15000)": result.total_income,
        "Net income (T1 23600)": result.net_income,
        "Taxable income (T1 26000)": result.taxable_income,
        "Federal income tax (after abatement)": result.federal.income_tax,
    }
    if result.provincial is not None:
        out[f"{result.provincial.code} income tax"] = result.provincial.income_tax
        for k, v in result.provincial.contributions.items():
            out[f"{result.provincial.code} {k.upper()}"] = v
    for k, v in result.federal.contributions.items():
        out[f"Federal {k.upper()}"] = v
    out["Total income tax"] = result.total_income_tax
    out["Total contributions"] = result.total_contributions
    out["Total payable"] = result.total_payable
    out["Instalments paid"] = result.instalments_paid
    out["Balance owing (estimate)"] = result.balance_owing
    out["Sales tax net remittance"] = D(result.sales_tax.get("net_remittance", ZERO))
    return out
