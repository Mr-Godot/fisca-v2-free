"""Business-use-of-home: federal T2125 versus Quebec TP-80.

Federal: business share of all eligible home expenses.
Quebec: business share of heating and electricity (lighting) in full, but
only 50% of the business share of the other home expenses.
Both are limited to business income before the home-office deduction; the
excess carries forward.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from fisca_free.models import HomeOfficeInput
from fisca_free.money import ZERO, D, clamp, money

DEFAULT_QUEBEC_LIMIT = Decimal("0.50")


def compute_home_office(hoi: HomeOfficeInput, income_before_home_office: Decimal,
                        quebec_limit: Decimal = DEFAULT_QUEBEC_LIMIT) -> dict[str, Any]:
    share = D(hoi.business_share)
    if share < ZERO or share > Decimal("1"):
        raise ValueError("home office business_share must be between 0 and 1")
    utilities = money(hoi.utilities_total())
    other = money(hoi.other_total())
    limit_income = clamp(D(income_before_home_office))

    fed_utilities = money(utilities * share)
    fed_other = money(other * share)
    fed_eligible = fed_utilities + fed_other
    fed_deductible = min(fed_eligible, limit_income)

    qc_utilities = fed_utilities
    qc_other = money(other * share * D(quebec_limit))
    qc_eligible = qc_utilities + qc_other
    qc_deductible = min(qc_eligible, limit_income)
    return {
        "business_share": share,
        "utilities_total": utilities,
        "other_total": other,
        "income_limit": money(limit_income),
        "federal": {
            "utilities": fed_utilities,
            "other": fed_other,
            "eligible": fed_eligible,
            "deductible": fed_deductible,
            "carryforward": fed_eligible - fed_deductible,
        },
        "quebec": {
            "utilities": qc_utilities,
            "other": qc_other,
            "eligible": qc_eligible,
            "deductible": qc_deductible,
            "carryforward": qc_eligible - qc_deductible,
        },
    }
