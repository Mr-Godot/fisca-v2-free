from decimal import Decimal

import pytest
from openpyxl import load_workbook

from fisca_free import DISCLAIMER_SHORT
from fisca_free.engine.calculator import compute
from fisca_free.intake.importer import validate_records
from fisca_free.models import CapitalAsset, HomeOfficeInput, TaxProfile
from fisca_free.safepath import UnsafePathError
from fisca_free.workbook.builder import SHEETS, write_workbook


@pytest.fixture
def built(tmp_path):
    profile = TaxProfile(jurisdiction="CA-QC", tax_year=2025, cca_enabled=True, home_office=True,
                         home_office_input=HomeOfficeInput(business_share=Decimal("0.1"), heating=Decimal("1000"),
                                                           rent=Decimal("10000")),
                         capital_assets=[CapitalAsset("=EVIL()", "50", cost=Decimal("2000"))])
    records = [
        {"date": "2025-01-10", "description": "Example Studio invoice", "amount": "40000", "category": "sales"},
        {"date": "2025-02-10", "description": "=CMD|' /C calc'!A0", "amount": "100", "category": "software",
         "receipt": "+1+1", "notes": "@SUM(A1:A9)"},
        {"date": "2025-03-10", "description": " =1+1", "amount": "50", "category": "office", "receipt": "-2+3",
         "notes": "card 4111 1111 1111 1111"},
    ]
    imported = validate_records(records, tax_year=2025)
    result = compute(profile, imported.transactions, imported.flags)
    path = write_workbook(tmp_path, "workbooks/review.xlsx", profile, imported.transactions, result)
    return load_workbook(path), result


def test_all_seven_tabs(built):
    wb, _ = built
    assert wb.sheetnames == list(SHEETS)


def test_disclaimer_present(built):
    wb, _ = built
    assert "NOT TAX ADVICE" in wb["README_DISCLAIMER"]["A4"].value
    assert wb["SUMMARY"]["B1"].value == DISCLAIMER_SHORT


def test_no_formulas_anywhere(built):
    wb, _ = built
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                assert cell.data_type != "f", (ws.title, cell.coordinate, cell.value)
                if isinstance(cell.value, str):
                    assert not cell.value.startswith(("=", "+", "-", "@")), cell.value


def test_injection_payloads_quoted(built):
    wb, _ = built
    values = {c.value for row in wb["TRANSACTIONS"].iter_rows() for c in row}
    assert "'=CMD|' /C calc'!A0" in values
    assert "'+1+1" in values and "'@SUM(A1:A9)" in values and "'=1+1" in values and "'-2+3" in values
    cca_values = {c.value for row in wb["CCA"].iter_rows() for c in row}
    assert "'=EVIL()" in cca_values


def test_pii_masked_in_workbook(built):
    wb, _ = built
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                assert "4111 1111" not in str(cell.value)


def test_numbers_are_numeric_with_currency_format(built):
    wb, result = built
    ws = wb["SUMMARY"]
    labels = {ws.cell(row=r, column=1).value: ws.cell(row=r, column=2) for r in range(4, ws.max_row + 1)}
    cell = labels["Total payable"]
    assert isinstance(cell.value, (int, float))
    assert Decimal(str(cell.value)) == result.total_payable
    assert '"$"' in cell.number_format


def test_frozen_headers(built):
    wb, _ = built
    assert wb["TRANSACTIONS"].freeze_panes == "A2"
    assert wb["FORM_LINES"].freeze_panes == "A2"


def test_review_and_form_lines_populated(built):
    wb, result = built
    assert wb["FORM_LINES"].max_row == len(result.form_lines) + 1
    assert wb["REVIEW"].max_row == len(result.review_flags) + 1
    assert wb["HOME_OFFICE"]["A2"].value == "Business share"


def test_rejects_traversal_and_extension(tmp_path):
    profile = TaxProfile(jurisdiction="CA-ON", tax_year=2025)
    result = compute(profile, [])
    with pytest.raises(UnsafePathError):
        write_workbook(tmp_path, "../x.xlsx", profile, [], result)
    with pytest.raises(ValueError):
        write_workbook(tmp_path, "x.csv", profile, [], result)


def test_empty_workbook_placeholders(tmp_path):
    profile = TaxProfile(jurisdiction="CA-FED", tax_year=2024)
    path = write_workbook(tmp_path, "w.xlsx", profile, [], compute(profile, []))
    wb = load_workbook(path)
    assert wb["CCA"]["A2"].value == "No capital assets claimed."
    assert wb["HOME_OFFICE"]["A2"].value == "No home office claimed."


def test_quebec_column_only_on_quebec_workbooks(tmp_path, built):
    wb, _ = built
    assert wb["HOME_OFFICE"]["C1"].value == "Quebec TP-80"
    home = HomeOfficeInput(business_share=Decimal("0.1"), heating=Decimal("1000"), rent=Decimal("10000"))
    profile = TaxProfile(jurisdiction="CA-ON", tax_year=2025, home_office=True, home_office_input=home)
    path = write_workbook(tmp_path, "on.xlsx", profile, [], compute(profile, []))
    ws = load_workbook(path)["HOME_OFFICE"]
    assert ws["B1"].value == "Federal T2125" and ws["C1"].value is None
    assert all(ws.cell(row=r, column=3).value is None for r in range(1, ws.max_row + 1))
    assert "Quebec" not in str([c.value for c in ws["A"]])
