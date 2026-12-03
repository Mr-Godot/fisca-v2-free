"""Loader for the bundled, verified statutory JSON tables."""

from __future__ import annotations

import json
from decimal import Decimal
from functools import lru_cache
from importlib import resources
from typing import Any

from fisca_free.money import D


class LawDataError(LookupError):
    """Raised when a statutory table or year is not available."""


@lru_cache(maxsize=None)
def _load(package: str, name: str) -> dict[str, Any]:
    ref = resources.files(package).joinpath(name)
    with ref.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_law(name: str) -> dict[str, Any]:
    """Load ``fisca_free/data/laws/<name>.json``."""
    if not name.replace("_", "").isalnum():
        raise LawDataError(f"invalid law table name: {name!r}")
    try:
        return _load("fisca_free.data.laws", f"{name}.json")
    except FileNotFoundError as exc:
        raise LawDataError(f"law table not found: {name}") from exc


def load_forms_catalog() -> dict[str, Any]:
    return _load("fisca_free.data.forms", "catalog.json")


def year_table(law: dict[str, Any], year: int) -> dict[str, Any]:
    years = law.get("years", {})
    key = str(int(year))
    if key not in years:
        raise LawDataError(
            f"{law.get('jurisdiction', 'table')} has no data for tax year {year}; "
            f"supported: {', '.join(sorted(years))}"
        )
    return years[key]


def parse_brackets(raw: list[list[Any]]) -> list[tuple[Decimal | None, Decimal]]:
    return [(None if upper is None else D(upper), D(r)) for upper, r in raw]


def opt_decimal(value: Any) -> Decimal | None:
    return None if value is None else D(value)
