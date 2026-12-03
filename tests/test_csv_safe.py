import csv
from decimal import Decimal

import pytest

from fisca_free.intake.csv_safe import is_dangerous, neutralize_cell, read_csv, rows_to_csv_string, write_csv
from fisca_free.safepath import UnsafePathError


@pytest.mark.parametrize("payload", [
    "=CMD|' /C calc'!A0", "+1+1", "-2+3", "@SUM(A1:A2)", " =1+1", "\t=1", "\r=1", "  @foo", "=HYPERLINK(\"x\")",
    "＝1+1", "\n=1",
])
def test_formula_payloads_neutralized(payload):
    out = neutralize_cell(payload)
    assert out.startswith("'")
    assert out[1:] == payload


@pytest.mark.parametrize("safe", ["Example Studio", "-12.50", "+15", "100", "", "a=b", "email@example.test"])
def test_safe_values_unchanged(safe):
    assert neutralize_cell(safe) == safe


@pytest.mark.parametrize("value", [Decimal("-5"), 3, None, True])
def test_non_strings_pass_through(value):
    assert neutralize_cell(value) is value


def test_is_dangerous_leading_whitespace():
    assert is_dangerous("   -cmd")
    assert not is_dangerous("   text")


def test_write_csv_neutralizes(tmp_path):
    path = write_csv(tmp_path, "out/x.csv", ["a", "b"], [["=1+1", Decimal("2.50")]])
    with path.open(newline="") as fh:
        rows = list(csv.reader(fh))
    assert rows[1] == ["'=1+1", "2.50"]


def test_write_csv_rejects_traversal(tmp_path):
    with pytest.raises(UnsafePathError):
        write_csv(tmp_path, "../escape.csv", ["a"], [])


def test_rows_to_csv_string():
    assert "'@x" in rows_to_csv_string(["h"], [["@x"]])


def test_read_csv_normalizes_headers(tmp_path):
    (tmp_path / "t.csv").write_text("﻿Date,Business Share\n2025-01-01,1\n", encoding="utf-8")
    rows = list(read_csv(tmp_path, "t.csv"))
    assert rows == [{"date": "2025-01-01", "business_share": "1"}]
