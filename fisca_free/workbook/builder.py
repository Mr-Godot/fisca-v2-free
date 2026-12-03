"""Formula-safe Excel review workbook.

The workbook contains only literal values (no formulas), so there is
nothing to break and nothing to inject. Every text cell goes through
``csv_safe.neutralize_cell`` before it is written.
"""

from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable, Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from fisca_free import DISCLAIMER_LONG, DISCLAIMER_SHORT, __version__
from fisca_free.engine.calculator import summary_dict
from fisca_free.intake.csv_safe import neutralize_cell
from fisca_free.models import TaxComputationResult, TaxProfile, Transaction
from fisca_free.privacy import mask_sensitive_text
from fisca_free.safepath import safe_resolve_within

SHEETS = ("README_DISCLAIMER", "SUMMARY", "TRANSACTIONS", "HOME_OFFICE", "CCA", "FORM_LINES", "REVIEW")
CURRENCY_FORMAT = '#,##0.00 "$";-#,##0.00 "$"'
RATE_FORMAT = "0.00%"
HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor="1F3A5F")
TITLE_FONT = Font(bold=True, size=14)
WARN_FILL = PatternFill("solid", fgColor="FFF4CE")


def _put(ws: Worksheet, row: int, col: int, value: Any, pct: bool = False):
    if isinstance(value, str):
        value = neutralize_cell(mask_sensitive_text(value))
    cell = ws.cell(row=row, column=col, value=value)
    if isinstance(value, Decimal):
        cell.number_format = RATE_FORMAT if pct else CURRENCY_FORMAT
    return cell


def _header(ws: Worksheet, headers: Sequence[str], row: int = 1) -> None:
    for col, title in enumerate(headers, start=1):
        cell = _put(ws, row, col, title)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(vertical="center")
    ws.freeze_panes = ws.cell(row=row + 1, column=1)


def _rows(ws: Worksheet, rows: Iterable[Sequence[Any]], start: int = 2) -> int:
    r = start
    for row in rows:
        for col, value in enumerate(row, start=1):
            _put(ws, r, col, value)
        r += 1
    return r


def _widths(ws: Worksheet, widths: Sequence[int]) -> None:
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def _readme(ws: Worksheet, profile: TaxProfile) -> None:
    _put(ws, 1, 1, "Fisca v2 Free review workbook").font = TITLE_FONT
    _put(ws, 3, 1, "DISCLAIMER").font = Font(bold=True, color="9C0006")
    c = _put(ws, 4, 1, DISCLAIMER_LONG)
    c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[4].height = 150
    info = [
        ("Version", __version__),
        ("Jurisdiction", profile.jurisdiction),
        ("Tax year", profile.tax_year),
        ("Filing type", profile.filing_type),
        ("Sales tax registered", "yes" if profile.gst_hst_qst_registered else "no"),
        ("Tabs", ", ".join(SHEETS)),
    ]
    for i, (k, v) in enumerate(info, start=6):
        _put(ws, i, 1, k).font = Font(bold=True)
        _put(ws, i, 2, v)
    _widths(ws, [110, 40])


def _summary(ws: Worksheet, result: TaxComputationResult) -> None:
    _put(ws, 1, 1, "DISCLAIMER").font = Font(bold=True, color="9C0006")
    c = _put(ws, 1, 2, DISCLAIMER_SHORT)
    c.alignment = Alignment(wrap_text=True)
    ws.row_dimensions[1].height = 60
    _header(ws, ["Item", "Amount (CAD)"], row=3)
    r = 4
    for label, amount in summary_dict(result).items():
        _put(ws, r, 1, label)
        _put(ws, r, 2, amount)
        r += 1
    for label, value in (("Effective rate", result.effective_rate), ("Marginal rate", result.marginal_rate)):
        _put(ws, r, 1, label)
        _put(ws, r, 2, value, pct=True)
        r += 1
    _widths(ws, [44, 90])


def _transactions(ws: Worksheet, txns: list[Transaction]) -> None:
    headers = ["Row", "Date", "Kind", "Category", "Description", "Amount", "Currency", "FX rate",
               "Amount CAD", "Business share", "GST", "QST", "HST", "Receipt", "Notes"]
    _header(ws, headers)
    rows = [[t.row, t.date.isoformat(), t.kind, t.category, t.description, t.amount, t.currency, t.fx_rate,
             t.amount_cad, t.business_share, t.gst, t.qst, t.hst, t.receipt, t.notes] for t in txns]
    _rows(ws, rows)
    for r in range(2, len(rows) + 2):
        ws.cell(row=r, column=8).number_format = "0.0000"
        ws.cell(row=r, column=10).number_format = RATE_FORMAT
    _widths(ws, [6, 12, 9, 18, 40, 14, 9, 9, 14, 13, 11, 11, 11, 16, 30])
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(1, len(rows) + 1)}"


def _home_office(ws: Worksheet, result: TaxComputationResult) -> None:
    quebec = result.jurisdiction == "CA-QC"
    _header(ws, ["Item", "Federal T2125", "Quebec TP-80"] if quebec else ["Item", "Federal T2125"])
    h = result.home_office
    if not h:
        _put(ws, 2, 1, "No home office claimed.")
        _widths(ws, [44, 18, 18])
        return
    f, q = h["federal"], h["quebec"]
    other_label = "Other home expenses (business share, Quebec 50% limit)" if quebec else \
        "Other home expenses (business share)"
    rows = [
        ["Business share", h["business_share"], h["business_share"]],
        ["Heating and electricity (business share)", f["utilities"], q["utilities"]],
        [other_label, f["other"], q["other"]],
        ["Eligible", f["eligible"], q["eligible"]],
        ["Income limit", h["income_limit"], h["income_limit"]],
        ["Deductible", f["deductible"], q["deductible"]],
        ["Carry forward", f["carryforward"], q["carryforward"]],
    ]
    if not quebec:
        rows = [row[:2] for row in rows]
    _rows(ws, rows)
    ws.cell(row=2, column=2).number_format = RATE_FORMAT
    if quebec:
        ws.cell(row=2, column=3).number_format = RATE_FORMAT
    _widths(ws, [54, 18, 18])


def _cca(ws: Worksheet, result: TaxComputationResult) -> None:
    headers = ["Asset", "Class", "Rate", "Opening UCC", "Additions", "Dispositions", "UCC before adj.",
               "First-year adj.", "Rule", "CCA", "Business share", "CCA claimed", "Closing UCC", "Recapture"]
    _header(ws, headers)
    rows = [[r["description"], r["class"], r["rate"], r["opening_ucc"], r["additions"], r["dispositions"],
             r["ucc_before_adjustment"], r["first_year_adjustment"], r["rule"], r["cca"], r["business_share"],
             r["cca_claimed"], r["closing_ucc"], r["recapture"]] for r in result.cca_schedule]
    _rows(ws, rows)
    for r in range(2, len(rows) + 2):
        ws.cell(row=r, column=3).number_format = RATE_FORMAT
        ws.cell(row=r, column=11).number_format = RATE_FORMAT
    if not rows:
        _put(ws, 2, 1, "No capital assets claimed.")
    _widths(ws, [30, 7, 8, 14, 14, 14, 15, 15, 12, 13, 13, 13, 14, 12])


def _form_lines(ws: Worksheet, result: TaxComputationResult) -> None:
    _header(ws, ["Form", "Line", "Label", "Amount (CAD)", "Source"])
    _rows(ws, [[li.form, li.line, li.label, li.amount, li.source] for li in result.form_lines])
    _widths(ws, [12, 9, 60, 16, 40])


def _review(ws: Worksheet, result: TaxComputationResult) -> None:
    _header(ws, ["Severity", "Code", "Row", "Field", "Message"])
    rows = [[f.severity, f.code, f.row if f.row is not None else "", f.field or "", f.message]
            for f in result.review_flags]
    _rows(ws, rows)
    for r, flag in enumerate(result.review_flags, start=2):
        if flag.severity in ("warning", "error"):
            for col in range(1, 6):
                ws.cell(row=r, column=col).fill = WARN_FILL
    if not rows:
        _put(ws, 2, 1, "No review items.")
    _widths(ws, [10, 26, 6, 14, 90])


def build_workbook(profile: TaxProfile, transactions: list[Transaction], result: TaxComputationResult) -> Workbook:
    wb = Workbook()
    wb.remove(wb.active)
    sheets = {name: wb.create_sheet(name) for name in SHEETS}
    _readme(sheets["README_DISCLAIMER"], profile)
    _summary(sheets["SUMMARY"], result)
    _transactions(sheets["TRANSACTIONS"], transactions)
    _home_office(sheets["HOME_OFFICE"], result)
    _cca(sheets["CCA"], result)
    _form_lines(sheets["FORM_LINES"], result)
    _review(sheets["REVIEW"], result)
    wb.properties.creator = "Fisca v2 Free"
    wb.properties.title = "Fisca review workbook"
    return wb


def write_workbook(root: str | os.PathLike[str], relpath: str | os.PathLike[str], profile: TaxProfile,
                   transactions: list[Transaction], result: TaxComputationResult) -> Path:
    target = safe_resolve_within(root, relpath)
    if target.suffix.lower() != ".xlsx":
        raise ValueError("workbook output must end with .xlsx")
    target.parent.mkdir(parents=True, exist_ok=True)
    build_workbook(profile, transactions, result).save(target)
    return target
