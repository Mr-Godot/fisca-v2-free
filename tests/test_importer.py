import json
import os
from decimal import Decimal

import pytest

from fisca_free.intake.importer import ImportError_, import_transactions, parse_share, validate_records
from fisca_free.safepath import UnsafePathError, safe_resolve_within

from .conftest import SAMPLE_ROWS, write_csv


def codes(result):
    return {f.code for f in result.flags}


def test_import_sample_csv(workspace):
    write_csv(workspace, SAMPLE_ROWS)
    r = import_transactions(workspace, "transactions.csv", tax_year=2025)
    assert len(r.transactions) == 3
    assert r.transactions[0].amount == Decimal("50000.00")
    assert r.transactions[2].category == "meals"
    assert r.rejected == 0


def test_import_json_with_decimals(workspace):
    data = {"transactions": [{"date": "2025-05-01", "description": "Fee", "amount": 1234.56, "category": "fees"}]}
    (workspace / "t.json").write_text(json.dumps(data))
    r = import_transactions(workspace, "t.json", tax_year=2025)
    assert r.transactions[0].amount == Decimal("1234.56")
    assert r.transactions[0].kind == "income"


def test_json_must_be_list(workspace):
    (workspace / "t.json").write_text('{"transactions": 5}')
    with pytest.raises(ImportError_):
        import_transactions(workspace, "t.json")


def test_invalid_json(workspace):
    (workspace / "t.json").write_text("{nope")
    with pytest.raises(ImportError_):
        import_transactions(workspace, "t.json")


@pytest.mark.parametrize("relpath", ["../outside.csv", "../../etc/passwd", "sub/../../x.csv"])
def test_path_traversal_rejected(workspace, relpath):
    with pytest.raises(UnsafePathError):
        import_transactions(workspace, relpath)


def test_absolute_path_outside_rejected(workspace, tmp_path):
    outside = tmp_path / "outside.csv"
    outside.write_text("date\n")
    with pytest.raises(UnsafePathError):
        import_transactions(workspace, str(outside))


def test_symlink_escape_rejected(workspace, tmp_path):
    target = tmp_path / "secret.csv"
    target.write_text("date\n")
    link = workspace / "link.csv"
    try:
        os.symlink(target, link)
    except OSError:
        pytest.skip("symlinks unavailable")
    with pytest.raises(UnsafePathError):
        import_transactions(workspace, "link.csv")


def test_nul_byte_rejected(workspace):
    with pytest.raises(UnsafePathError):
        safe_resolve_within(workspace, "a\x00b.csv")


def test_unsupported_extension(workspace):
    (workspace / "t.txt").write_text("x")
    with pytest.raises(ImportError_):
        import_transactions(workspace, "t.txt")


def test_bad_date_rejected():
    r = validate_records([{"date": "15/01/2025", "amount": "10", "category": "sales"}])
    assert r.rejected == 1 and "invalid_row" in codes(r)


def test_bad_amount_rejected():
    r = validate_records([{"date": "2025-01-01", "amount": "ten", "category": "sales"}])
    assert r.rejected == 1


def test_zero_amount_rejected():
    r = validate_records([{"date": "2025-01-01", "amount": "0", "category": "sales"}])
    assert r.rejected == 1


def test_negative_amount_flagged():
    r = validate_records([{"date": "2025-01-01", "amount": "-10", "category": "software", "receipt": "R"}])
    assert "negative_amount" in codes(r)
    assert len(r.transactions) == 1


@pytest.mark.parametrize("share", ["1.5", "-0.1", "150%"])
def test_business_share_out_of_range(share):
    r = validate_records([{"date": "2025-01-01", "amount": "10", "category": "software", "business_share": share}])
    assert r.rejected == 1


def test_business_share_percent():
    assert parse_share("40%") == Decimal("0.4")
    assert parse_share("") == Decimal("1")


def test_unknown_category_mapped_with_flag():
    r = validate_records([{"date": "2025-01-01", "amount": "10", "category": "yachts", "receipt": "R"}])
    assert r.transactions[0].category == "other"
    assert "unknown_category" in codes(r)


def test_missing_category_flag():
    r = validate_records([{"date": "2025-01-01", "amount": "10", "kind": "income"}])
    assert r.transactions[0].category == "other_income"
    assert "missing_category" in codes(r)


def test_kind_category_conflict():
    r = validate_records([{"date": "2025-01-01", "amount": "10", "kind": "income", "category": "rent"}])
    assert r.rejected == 1


def test_foreign_currency_needs_fx():
    r = validate_records([{"date": "2025-01-01", "amount": "10", "category": "sales", "currency": "USD"}])
    assert r.rejected == 1 and "missing_fx_rate" in codes(r)


def test_bad_currency_code():
    r = validate_records([{"date": "2025-01-01", "amount": "10", "category": "sales", "currency": "dollars"}])
    assert r.rejected == 1


def test_negative_gst_rejected():
    r = validate_records([{"date": "2025-01-01", "amount": "10", "category": "sales", "gst": "-1"}])
    assert r.rejected == 1


def test_unusual_gst_flagged():
    r = validate_records([{"date": "2025-01-01", "amount": "100", "category": "sales", "gst": "20"}])
    assert "gst_unusual" in codes(r)


def test_missing_receipt_flag():
    r = validate_records([{"date": "2025-01-01", "amount": "100", "category": "software"}])
    assert "missing_receipt" in codes(r)


def test_outside_tax_year_excluded():
    r = validate_records([{"date": "2024-12-31", "amount": "100", "category": "sales"}], tax_year=2025)
    assert r.transactions == [] and "outside_tax_year" in codes(r)


def test_duplicate_flag():
    row = {"date": "2025-01-01", "amount": "100", "category": "sales", "description": "Invoice"}
    r = validate_records([row, dict(row)])
    assert "possible_duplicate" in codes(r)


def test_sin_and_card_masked_in_description_and_notes():
    r = validate_records([{"date": "2025-01-01", "amount": "100", "category": "software", "receipt": "R",
                           "description": "SIN 123 456 789 refund", "notes": "paid with 4111-1111-1111-1111"}])
    t = r.transactions[0]
    assert "123 456 789" not in t.description and "***-***-789" in t.description
    assert t.notes == "paid with ****1111"
    assert "pii_masked" in codes(r)
    assert all("4111" not in f.message for f in r.flags)


def test_non_dict_record():
    r = validate_records(["not a dict"])
    assert r.rejected == 1
