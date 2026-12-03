"""Formula-injection neutralization for every cell written to Excel or CSV.

Spreadsheet applications treat cells starting with ``=``, ``+``, ``-``,
``@``, tab or carriage return as formulas or DDE payloads. Any such text
(including when preceded by whitespace) is prefixed with a single quote so
it is rendered as inert text. Plain numeric strings such as ``-12.50`` are
left alone so negative amounts keep working.
"""

from __future__ import annotations

import csv
import io
import os
import re
import unicodedata
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence

from fisca_free.safepath import safe_resolve_within

FORMULA_TRIGGERS = ("=", "+", "-", "@", "\t", "\r", "\n", "＝", "＋", "－", "＠")
_NUMERIC_RE = re.compile(r"^[+-]?(?:\d+(?:[.,]\d+)*|\.\d+)$")


def _strip_invisible(value: str) -> str:
    """Drop leading whitespace (any Unicode space) and format characters (BOM, zero-width)."""
    i = 0
    while i < len(value) and (value[i].isspace() or unicodedata.category(value[i]) in ("Zs", "Cf")):
        i += 1
    return value[i:]


def is_dangerous(value: str) -> bool:
    if not value:
        return False
    if value[0] in FORMULA_TRIGGERS:
        return not _NUMERIC_RE.match(value)
    stripped = _strip_invisible(value)
    if stripped != value and stripped and stripped[0] in FORMULA_TRIGGERS:
        return True
    return False


def neutralize_cell(value: Any) -> Any:
    """Return a spreadsheet-safe version of ``value``.

    Non-string values (Decimal, int, date, None) pass through unchanged so
    numeric cells keep their type. Strings that could be interpreted as a
    formula are prefixed with a single quote.
    """
    if value is None or isinstance(value, (bool, int, Decimal)):
        return value
    if not isinstance(value, str):
        return value
    if is_dangerous(value):
        return "'" + value
    return value


def neutralize_row(row: Iterable[Any]) -> list[Any]:
    return [neutralize_cell(v) for v in row]


def _csv_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(neutralize_cell(value) if isinstance(value, str) else value)


def write_csv(root: str | os.PathLike[str], relpath: str | os.PathLike[str],
              header: Sequence[str], rows: Iterable[Sequence[Any]]) -> Path:
    """Write a CSV inside ``root`` with every cell neutralized."""
    target = safe_resolve_within(root, relpath)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow([_csv_text(h) for h in header])
        for row in rows:
            writer.writerow([_csv_text(v) for v in row])
    return target


def rows_to_csv_string(header: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([_csv_text(h) for h in header])
    for row in rows:
        writer.writerow([_csv_text(v) for v in row])
    return buf.getvalue()


def read_csv(root: str | os.PathLike[str], relpath: str | os.PathLike[str],
             max_bytes: int = 20 * 1024 * 1024) -> Iterator[dict[str, str]]:
    """Read a CSV inside ``root`` as dicts with normalized lowercase headers."""
    source = safe_resolve_within(root, relpath)
    if source.stat().st_size > max_bytes:
        raise ValueError("CSV file is too large to import safely")
    with source.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            return
        reader.fieldnames = [(h or "").strip().lower().replace(" ", "_") for h in reader.fieldnames]
        for row in reader:
            yield {k: (v if v is not None else "") for k, v in row.items() if k is not None}
