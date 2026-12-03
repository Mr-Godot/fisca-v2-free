"""Core dataclasses. Every money amount and rate is a ``Decimal``."""

from __future__ import annotations

import datetime as _dt
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from typing import Any

from fisca_free.money import ZERO

FILING_TYPES = ("sole_proprietor", "individual")
HARNESSES = ("claude", "codex", "gemini", "cursor", "opencode", "local-ollama", "standalone-cli")
JURISDICTION_CODES = ("CA-QC", "CA-ON", "CA-FED")

# Transaction categories mapped to CRA T2125 lines.
EXPENSE_CATEGORIES: dict[str, str] = {
    "advertising": "8521",
    "meals": "8523",
    "insurance": "8690",
    "office": "8810",
    "supplies": "8811",
    "professional_fees": "8860",
    "rent": "8910",
    "utilities": "9220",
    "telephone": "9220",
    "internet": "9220",
    "software": "9270",
    "other": "9270",
    "vehicle": "9281",
}
INCOME_CATEGORIES: dict[str, str] = {
    "sales": "8000",
    "fees": "8000",
    "other_income": "8000",
}
ALL_CATEGORIES = {**EXPENSE_CATEGORIES, **INCOME_CATEGORIES}


@dataclass
class HomeOfficeInput:
    """Business-use-of-home inputs for the tax year (full household amounts)."""

    business_share: Decimal = ZERO
    heating: Decimal = ZERO
    electricity: Decimal = ZERO
    insurance: Decimal = ZERO
    maintenance: Decimal = ZERO
    rent: Decimal = ZERO
    mortgage_interest: Decimal = ZERO
    property_taxes: Decimal = ZERO
    condo_fees: Decimal = ZERO
    other: Decimal = ZERO

    UTILITY_FIELDS = ("heating", "electricity")
    OTHER_FIELDS = (
        "insurance",
        "maintenance",
        "rent",
        "mortgage_interest",
        "property_taxes",
        "condo_fees",
        "other",
    )

    def utilities_total(self) -> Decimal:
        return sum((getattr(self, f) for f in self.UTILITY_FIELDS), ZERO)

    def other_total(self) -> Decimal:
        return sum((getattr(self, f) for f in self.OTHER_FIELDS), ZERO)


@dataclass
class TaxProfile:
    jurisdiction: str = "CA-QC"
    tax_year: int = 2025
    filing_type: str = "sole_proprietor"
    gst_hst_qst_registered: bool = False
    home_office: bool = False
    vehicle: bool = False
    cca_enabled: bool = False
    multi_currency: bool = False
    harness: str = "standalone-cli"
    disclaimer_accepted: bool = False
    created_at: str = ""
    schema_version: int = 1
    other_income: Decimal = ZERO
    instalments_paid: Decimal = ZERO
    home_office_input: HomeOfficeInput | None = None
    capital_assets: list["CapitalAsset"] = field(default_factory=list)


@dataclass
class Transaction:
    date: _dt.date
    description: str
    amount: Decimal
    kind: str  # "income" or "expense"
    category: str
    currency: str = "CAD"
    fx_rate: Decimal = Decimal("1")
    business_share: Decimal = Decimal("1")
    gst: Decimal = ZERO
    qst: Decimal = ZERO
    hst: Decimal = ZERO
    receipt: str = ""
    notes: str = ""
    row: int = 0

    @property
    def amount_cad(self) -> Decimal:
        return self.amount * self.fx_rate

    @property
    def sales_tax_cad(self) -> Decimal:
        return (self.gst + self.qst + self.hst) * self.fx_rate


@dataclass
class CapitalAsset:
    description: str
    cca_class: str
    cost: Decimal = ZERO
    opening_ucc: Decimal = ZERO
    disposal_proceeds: Decimal = ZERO
    business_share: Decimal = Decimal("1")
    acquisition_date: _dt.date | None = None
    aiip: bool = False


@dataclass
class ReviewFlag:
    severity: str  # "info", "warning", "error"
    code: str
    message: str
    row: int | None = None
    field: str | None = None


@dataclass
class FormLineItem:
    form: str
    line: str
    label: str
    amount: Decimal
    source: str = ""


@dataclass
class JurisdictionSummary:
    code: str
    name: str
    taxable_income: Decimal = ZERO
    tax_before_credits: Decimal = ZERO
    non_refundable_credits: Decimal = ZERO
    income_tax: Decimal = ZERO
    contributions: dict[str, Decimal] = field(default_factory=dict)
    deductions: dict[str, Decimal] = field(default_factory=dict)
    other: dict[str, Decimal] = field(default_factory=dict)
    total: Decimal = ZERO


@dataclass
class TaxComputationResult:
    tax_year: int
    jurisdiction: str
    gross_business_income: Decimal
    net_business_income: Decimal
    total_income: Decimal
    net_income: Decimal
    taxable_income: Decimal
    federal: JurisdictionSummary
    provincial: JurisdictionSummary | None
    total_income_tax: Decimal
    total_contributions: Decimal
    total_payable: Decimal
    instalments_paid: Decimal
    balance_owing: Decimal
    effective_rate: Decimal
    marginal_rate: Decimal
    sales_tax: dict[str, Decimal]
    form_lines: list[FormLineItem]
    review_flags: list[ReviewFlag]
    cca_schedule: list[dict[str, Any]]
    home_office: dict[str, Any]
    sources: dict[str, str]
    disclaimer: str


def to_jsonable(obj: Any) -> Any:
    """Convert dataclasses, Decimals and dates into JSON-safe structures."""
    if hasattr(obj, "__dataclass_fields__"):
        return to_jsonable(asdict(obj))
    if isinstance(obj, Decimal):
        return format(obj, "f")
    if isinstance(obj, (_dt.date, _dt.datetime)):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    return obj
