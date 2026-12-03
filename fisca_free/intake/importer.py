"""Safe CSV / JSON transaction importer.

Every path is confined to the workspace root, every amount is parsed as
``Decimal``, and any SIN / card / bank number found in free text is masked
before the transaction is stored or echoed in a review flag.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable

from fisca_free.intake.csv_safe import read_csv
from fisca_free.models import (
    ALL_CATEGORIES,
    EXPENSE_CATEGORIES,
    INCOME_CATEGORIES,
    ReviewFlag,
    Transaction,
)
from fisca_free.money import ZERO, D, MoneyError
from fisca_free.privacy import mask_sensitive_text
from fisca_free.safepath import safe_resolve_within

MAX_JSON_BYTES = 20 * 1024 * 1024
MAX_RECORDS = 100_000
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d")
LARGE_AMOUNT = Decimal("25000")
RECEIPT_THRESHOLD = Decimal("0")


class ImportError_(ValueError):
    """Raised for files that cannot be imported at all."""


@dataclass
class ImportResult:
    transactions: list[Transaction] = field(default_factory=list)
    flags: list[ReviewFlag] = field(default_factory=list)
    rejected: int = 0

    @property
    def errors(self) -> list[ReviewFlag]:
        return [f for f in self.flags if f.severity == "error"]


def parse_date(raw: str) -> dt.date:
    text = (raw or "").strip()
    for fmt in _DATE_FORMATS:
        try:
            return dt.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError("invalid date; use YYYY-MM-DD")


def parse_share(raw: Any) -> Decimal:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return Decimal("1")
    text = str(raw).strip() if not isinstance(raw, (int, Decimal)) else raw
    if isinstance(text, str) and text.endswith("%"):
        value = D(text[:-1]) / Decimal("100")
    else:
        value = D(text)
    if value < ZERO or value > Decimal("1"):
        raise ValueError("business_share must be between 0 and 1")
    return value


def _opt_amount(raw: Any) -> Decimal:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return ZERO
    value = D(raw)
    if value < ZERO:
        raise MoneyError("sales tax amounts cannot be negative")
    return value


def _flag(result: ImportResult, severity: str, code: str, message: str,
          row: int | None = None, field_name: str | None = None) -> None:
    result.flags.append(ReviewFlag(severity=severity, code=code, message=mask_sensitive_text(message),
                                   row=row, field=field_name))


def _normalize_record(rec: dict[str, Any]) -> dict[str, Any]:
    return {str(k).strip().lower().replace(" ", "_"): v for k, v in rec.items()}


def validate_records(records: Iterable[dict[str, Any]], tax_year: int | None = None,
                     multi_currency: bool = True) -> ImportResult:
    result = ImportResult()
    seen: dict[tuple[Any, ...], int] = {}
    for idx, raw in enumerate(records, start=1):
        if not isinstance(raw, dict):
            _flag(result, "error", "bad_record", "record is not an object", idx)
            result.rejected += 1
            continue
        rec = _normalize_record(raw)
        try:
            txn = _build_transaction(rec, idx, result, tax_year, multi_currency)
        except (ValueError, MoneyError) as exc:
            _flag(result, "error", "invalid_row", f"row rejected: {exc}", idx)
            result.rejected += 1
            continue
        if txn is None:
            result.rejected += 1
            continue
        key = (txn.date, txn.amount, txn.description.lower(), txn.kind)
        if key in seen:
            _flag(result, "warning", "possible_duplicate",
                  f"possible duplicate of row {seen[key]}", idx)
        else:
            seen[key] = idx
        result.transactions.append(txn)
    return result


def _build_transaction(rec: dict[str, Any], idx: int, result: ImportResult,
                       tax_year: int | None, multi_currency: bool) -> Transaction | None:
    date = parse_date(str(rec.get("date", "")))
    description = mask_sensitive_text(str(rec.get("description", "") or "").strip())
    notes = mask_sensitive_text(str(rec.get("notes", "") or "").strip())
    raw_receipt = str(rec.get("receipt", "") or "").strip()
    receipt = mask_sensitive_text(raw_receipt)
    raw_desc = str(rec.get("description", "") or "")
    raw_notes = str(rec.get("notes", "") or "")
    if description != raw_desc.strip() or notes != raw_notes.strip() or receipt != raw_receipt:
        _flag(result, "warning", "pii_masked",
              "sensitive number (SIN, card or account) detected and masked; remove it from the source file", idx)
    if not description:
        _flag(result, "warning", "missing_description", "description is empty", idx, "description")

    amount = D(rec.get("amount"))
    if amount == ZERO:
        raise ValueError("amount must not be zero")
    if amount < ZERO:
        _flag(result, "warning", "negative_amount",
              "negative amount treated as a refund or reversal", idx, "amount")

    category = str(rec.get("category", "") or "").strip().lower()
    kind = str(rec.get("kind", "") or rec.get("type", "") or "").strip().lower()
    if kind not in ("", "income", "expense"):
        raise ValueError("kind must be 'income' or 'expense'")
    if not category:
        _flag(result, "warning", "missing_category", "category missing; review and categorize", idx, "category")
        category = "other_income" if kind == "income" else "other"
    elif category not in ALL_CATEGORIES:
        _flag(result, "warning", "unknown_category",
              f"unknown category {category[:30]!r}; mapped to 'other'", idx, "category")
        category = "other_income" if kind == "income" else "other"
    if not kind:
        kind = "income" if category in INCOME_CATEGORIES else "expense"
    if kind == "income" and category in EXPENSE_CATEGORIES:
        raise ValueError("income row uses an expense category")
    if kind == "expense" and category in INCOME_CATEGORIES:
        raise ValueError("expense row uses an income category")

    currency = str(rec.get("currency", "") or "CAD").strip().upper()
    if not _CURRENCY_RE.match(currency):
        raise ValueError("currency must be a 3-letter ISO code")
    fx_raw = rec.get("fx_rate")
    if currency == "CAD":
        fx_rate = Decimal("1")
    else:
        if not multi_currency:
            _flag(result, "warning", "multi_currency_disabled",
                  "foreign currency row while multi_currency is off in the profile", idx, "currency")
        if fx_raw is None or str(fx_raw).strip() == "":
            _flag(result, "error", "missing_fx_rate",
                  f"{currency} row needs an fx_rate to CAD (Bank of Canada rate)", idx, "fx_rate")
            return None
        fx_rate = D(fx_raw)
        if fx_rate <= ZERO:
            raise ValueError("fx_rate must be positive")

    share = parse_share(rec.get("business_share"))
    gst = _opt_amount(rec.get("gst"))
    qst = _opt_amount(rec.get("qst"))
    hst = _opt_amount(rec.get("hst"))
    base = abs(amount)
    if gst > base * Decimal("0.0525") + Decimal("0.05"):
        _flag(result, "warning", "gst_unusual", "GST is higher than 5% of the amount", idx, "gst")
    if qst > base * Decimal("0.105") + Decimal("0.05"):
        _flag(result, "warning", "qst_unusual", "QST is higher than 9.975% of the amount", idx, "qst")
    if hst > base * Decimal("0.155") + Decimal("0.05"):
        _flag(result, "warning", "hst_unusual", "HST is higher than 15% of the amount", idx, "hst")
    if hst > ZERO and (gst > ZERO or qst > ZERO):
        _flag(result, "warning", "mixed_sales_tax", "row has both HST and GST/QST", idx)

    if kind == "expense" and not receipt and base > RECEIPT_THRESHOLD:
        _flag(result, "warning", "missing_receipt", "expense has no receipt reference", idx, "receipt")
    if base * fx_rate >= LARGE_AMOUNT:
        _flag(result, "info", "large_amount", "unusually large amount; confirm it is not a capital asset", idx,
              "amount")
    if tax_year is not None and date.year != int(tax_year):
        _flag(result, "warning", "outside_tax_year",
              f"dated {date.isoformat()}, outside tax year {tax_year}; excluded from totals", idx, "date")
        return None
    if category == "meals" and share < Decimal("1"):
        _flag(result, "info", "meals_partial_share", "meals row has a partial business share", idx)

    return Transaction(
        date=date, description=description, amount=amount, kind=kind, category=category,
        currency=currency, fx_rate=fx_rate, business_share=share, gst=gst, qst=qst, hst=hst,
        receipt=receipt, notes=notes, row=idx,
    )


def import_transactions(root: str | os.PathLike[str], relpath: str | os.PathLike[str],
                        tax_year: int | None = None, multi_currency: bool = True) -> ImportResult:
    """Import a ``.csv`` or ``.json`` file located inside ``root``."""
    path = safe_resolve_within(root, relpath)
    if not path.is_file():
        raise ImportError_("transactions file not found")
    suffix = path.suffix.lower()
    if suffix == ".csv":
        records: list[dict[str, Any]] = list(read_csv(path.parent, path.name))
    elif suffix == ".json":
        records = _read_json_records(path)
    else:
        raise ImportError_("unsupported file type; use .csv or .json")
    if len(records) > MAX_RECORDS:
        raise ImportError_(f"too many transactions (limit {MAX_RECORDS:,})")
    return validate_records(records, tax_year=tax_year, multi_currency=multi_currency)


def _read_json_records(path: Path) -> list[dict[str, Any]]:
    if path.stat().st_size > MAX_JSON_BYTES:
        raise ImportError_("JSON file is too large to import safely")
    try:
        data = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
    except json.JSONDecodeError as exc:
        raise ImportError_(f"invalid JSON at line {exc.lineno}") from exc
    except RecursionError as exc:
        raise ImportError_("JSON is nested too deeply") from exc
    if isinstance(data, dict):
        data = data.get("transactions", [])
    if not isinstance(data, list):
        raise ImportError_("JSON must be a list of transactions or an object with 'transactions'")
    return data
