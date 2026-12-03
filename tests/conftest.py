"""Shared fixtures. All names and figures are fictional round numbers."""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from pathlib import Path

import pytest

from fisca_free.models import Transaction

CSV_HEADER = "date,description,amount,kind,category,currency,fx_rate,business_share,gst,qst,hst,receipt,notes\n"


def txn(amount: str, category: str = "sales", kind: str | None = None, **kw) -> Transaction:
    if kind is None:
        kind = "income" if category in ("sales", "fees", "other_income") else "expense"
    base = dict(date=dt.date(2025, 6, 1), description="Example Studio", amount=Decimal(amount), kind=kind,
                category=category)
    base.update(kw)
    return Transaction(**base)


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    ws = tmp_path / "ws"
    ws.mkdir()
    return ws


def write_profile(ws: Path, **overrides) -> Path:
    data = {
        "schema_version": 1, "jurisdiction": "CA-QC", "tax_year": 2025, "filing_type": "sole_proprietor",
        "gst_hst_qst_registered": False, "home_office": False, "vehicle": False, "cca_enabled": False,
        "multi_currency": False, "harness": "standalone-cli", "disclaimer_accepted": True,
        "created_at": "2025-01-01T00:00:00+00:00",
    }
    data.update(overrides)
    path = ws / "fisca-profile.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def write_csv(ws: Path, body: str, name: str = "transactions.csv") -> Path:
    path = ws / name
    path.write_text(CSV_HEADER + body, encoding="utf-8")
    return path


SAMPLE_ROWS = (
    "2025-01-15,Example Studio invoice 001,50000.00,income,sales,CAD,,1,,,,INV-001,\n"
    "2025-02-01,Design software,1000.00,expense,software,CAD,,1,,,,R-1,\n"
    "2025-03-01,Client lunch with Alex Example,600.00,expense,meals,CAD,,1,,,,R-2,\n"
)


@pytest.fixture
def sample_workspace(workspace: Path) -> Path:
    write_profile(workspace)
    write_csv(workspace, SAMPLE_ROWS)
    return workspace
