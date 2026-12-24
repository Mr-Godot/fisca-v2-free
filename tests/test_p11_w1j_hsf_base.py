"""TP-1 line 446: the Health Services Fund base is Schedule F line 70.

Source: Revenu Quebec Schedule F, TP-1.D.F-V (2025-12), Contribution to the Health Services Fund,
https://www.revenuquebec.ca/documents/en/formulaires/tp/2025-12/TP-1.D.F-V%282025-12%29.pdf
Line 43 is the QPIP deduction (Schedule R, line 26). Line 43.1 is the QPP deduction (Schedule U, lines 101,
103 and 115). Line 70 is income after those lines. Part B for 2025: 1% above $18,130, at most $150; above
$63,060, $150 plus 1% of the excess, at most $1,000. Earlier years use the same form for their year.
"""

from decimal import Decimal

import pytest

from fisca_free.jurisdictions import get
from fisca_free.jurisdictions.base import ProvincialContext

QC = get("CA-QC")


def compute(year, income):
    payroll = QC.compute_payroll_contributions(year, Decimal(income))
    ctx = ProvincialContext(tax_year=year, net_business_income=Decimal(income), other_income=Decimal("0"),
                            payroll=payroll, federal_net_income=Decimal(income))
    return QC.compute_provincial_tax(ctx)


@pytest.mark.parametrize("year,income,expected", [
    # 2018: 15,000 - 621.00 - 63.75 (QPP, QPIP) = 14,315.25, under 14,665
    (2018, "15000", "0.00"),
    # 2021: 60,000 - 3,616.00 - 230.40 = 56,153.60; 150 + 1% x (56,153.60 - 53,410)
    (2021, "60000", "177.44"),
    # 2025: 120,000 - 5,809.20 - 376.32 = 113,814.48; 150 + 1% x (113,814.48 - 63,060)
    (2025, "120000", "657.54"),
])
def test_line_446_uses_schedule_f_line_70(year, income, expected):
    summary = compute(year, income)
    line_446 = [li.amount for li in QC.form_lines(summary) if li.line == "446"]
    assert line_446 == [Decimal(expected)]
    assert summary.contributions["hsf"] == Decimal(expected)
