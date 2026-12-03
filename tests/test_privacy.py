from pathlib import Path

import pytest

from fisca_free.privacy import luhn_valid, mask_sensitive_text, redact_all, scan_directory, scan_text

SIN_DIGITS = "123456789"


@pytest.mark.parametrize("sep", [" ", "-", ".", "•", "/", " ", "·", " - ", " "])
def test_sin_all_separators(sep):
    text = f"SIN {SIN_DIGITS[:3]}{sep}{SIN_DIGITS[3:6]}{sep}{SIN_DIGITS[6:]}"
    out = mask_sensitive_text(text)
    assert out == "SIN ***-***-789"


@pytest.mark.parametrize("prefix", ["SIN", "NAS", "sin:", "NAS #", "Social Insurance Number:",
                                    "numero d'assurance sociale"])
def test_sin_bare_after_keyword(prefix):
    out = mask_sensitive_text(f"{prefix} {SIN_DIGITS}")
    assert SIN_DIGITS not in out and out.endswith("***-***-789")


def test_bare_nine_digits_without_keyword_not_masked():
    assert mask_sensitive_text("invoice 123456789") == "invoice 123456789"


@pytest.mark.parametrize("card", [
    "4111 1111 1111 1111", "4111-1111-1111-1111", "4111111111111111", "4111.1111.1111.1111",
    "5500 0000 0000 0004", "3782 822463 10005", "4111 1111 1111 1111",
])
def test_card_masked_last4(card):
    out = mask_sensitive_text(f"paid {card} today")
    digits = "".join(c for c in card if c.isdigit())
    assert out == f"paid ****{digits[-4:]} today"


@pytest.mark.parametrize("text", [
    "2025-01-15", "2025/03/31", "15.01.2025", "$1,234,567.89", "1234.56", "Total: 12 345,67 $",
    "phone 514-555-0123", "2024-01-15 2024-02-15 2024-03-15", "amount 123 456 789,00", "ts 1700000000000",
    "v1.2.3", "ref 1234567890123456",
])
def test_no_false_positives(text):
    assert mask_sensitive_text(text) == text


def test_bank_account_masked():
    assert mask_sensitive_text("account # 98765432") == "account # ****5432"
    assert mask_sensitive_text("deposit 12345-001-1234567") == "deposit *****-***-****4567"


def test_luhn():
    assert luhn_valid("4111111111111111")
    assert not luhn_valid("4111111111111112")
    assert not luhn_valid("abc")


def test_redact_all_masks_secrets_and_terms():
    token = "gh" + "p_" + "A" * 36
    out = redact_all(f"token {token} for Alex Example", denylist=["Alex Example"])
    assert token not in out and "Alex Example" not in out


def _fake_secrets():
    return {
        "aws_access_key": "AKIA" + "ABCDEFGHIJKLMNOP",
        "github_token": "gh" + "p_" + "x" * 36,
        "anthropic_key": "sk-" + "ant-" + "y" * 30,
        "openai_key": "sk-" + "z" * 40,
        "slack_token": "xo" + "xb-" + "1" * 20,
        "google_api_key": "AI" + "za" + "B" * 35,
        "stripe_key": "sk" + "_live_" + "C" * 24,
        "generic_secret": "api_key = " + "Q" * 24,
        "private_key": "-----BEGIN RSA " + "PRIVATE KEY-----",
    }


@pytest.mark.parametrize("rule", list(_fake_secrets()))
def test_scan_detects_secrets_without_leaking(rule):
    secret = _fake_secrets()[rule]
    findings = scan_text(f"config: {secret}")
    assert rule in {f.rule for f in findings}
    for f in findings:
        assert secret not in f.snippet


def test_scan_directory(tmp_path: Path):
    (tmp_path / "clean.md").write_text("Example Studio earned 1,000.00 on 2025-01-01\n")
    (tmp_path / "notes.txt").write_text("line one\nSIN 123-456-789\n")
    (tmp_path / "pay.csv").write_text("date,notes\n2025-01-01,card 4111 1111 1111 1111\n")
    (tmp_path / "image.png").write_bytes(b"\x89PNG 123-456-789")
    git = tmp_path / ".git"
    git.mkdir()
    (git / "x.txt").write_text("SIN 123-456-789")
    findings = scan_directory(tmp_path)
    got = {(f.file, f.line, f.rule) for f in findings}
    assert got == {("notes.txt", 2, "sin"), ("pay.csv", 2, "card_number")}
    assert all("123-456" not in f.snippet and "4111 1111" not in f.snippet for f in findings)


def test_scan_denylist(tmp_path: Path):
    (tmp_path / "a.txt").write_text("Meeting with Alex Example\n")
    findings = scan_directory(tmp_path, ["alex example"])
    assert [f.rule for f in findings] == ["denylist"]
    assert "Alex Example" not in findings[0].snippet


def test_scan_missing_path(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        scan_directory(tmp_path / "missing")


def test_scan_single_file(tmp_path: Path):
    f = tmp_path / "one.json"
    f.write_text('{"sin": "NAS 123456789"}')
    assert [x.rule for x in scan_directory(f)] == ["sin"]


def test_date_after_account_keyword_not_masked():
    assert mask_sensitive_text("savings 2025-01-15 transfer") == "savings 2025-01-15 transfer"


# Regression: linear-time PII regexes (no cubic backtracking on long whitespace runs).
@pytest.mark.parametrize("keyword", ["account", "SIN", "acct", "NAS", "social insurance number", "savings"])
def test_long_whitespace_runs_are_linear(keyword):
    import time

    line = keyword + " " * 10000 + "x"
    start = time.perf_counter()
    assert mask_sensitive_text(line) == line
    assert scan_text(line) == []
    assert time.perf_counter() - start < 0.1


@pytest.mark.parametrize("text", ['{"sin": "123456789"}', "{'SIN': '123456789'}", 'sin="123456789"',
                                  "SIN123456789", "NAS: 123456789", "SIN no. 123456789"])
def test_sin_quoted_or_compact_after_keyword(text):
    out = mask_sensitive_text(text)
    assert SIN_DIGITS not in out and "***-***-789" in out
    assert "sin" in {f.rule for f in scan_text(text)}


def test_pem_private_key_block_redacted():
    body = "MIIEow" + "IBAAKCAQEA" * 5
    pem = "-----BEGIN RSA " + "PRIVATE KEY-----\n" + body + "\n-----END RSA " + "PRIVATE KEY-----"
    out = redact_all("before\n" + pem + "\nafter")
    assert body not in out and out.startswith("before\n") and out.endswith("\nafter")
    unterminated = redact_all("-----BEGIN " + "PRIVATE KEY-----\n" + body)
    assert body not in unterminated


@pytest.mark.parametrize("sep", ["\u2011", "\u2212", "\u2014", "\u2010", "_", "    ", "\u3000", "\u2009", "\u200b"])
def test_sin_unicode_and_wide_separators(sep):
    text = f"id {SIN_DIGITS[:3]}{sep}{SIN_DIGITS[3:6]}{sep}{SIN_DIGITS[6:]} end"
    out = mask_sensitive_text(text)
    assert out == "id ***-***-789 end"
    assert "sin" in {f.rule for f in scan_text(text)}


@pytest.mark.parametrize("card", ["4111 1111-1111 1111", "4111  1111  1111  1111", "4111/1111/1111/1111",
                                  "4111_1111_1111_1111", "4111–1111–1111–1111",
                                  "4111 1111-1111 1111"])
def test_card_mixed_and_unicode_separators(card):
    out = mask_sensitive_text(f"paid {card} ok")
    assert out == "paid ****1111 ok"
    assert "card_number" in {f.rule for f in scan_text(card)}


@pytest.mark.parametrize("text", ["Design – phase 2", "INV-2025-001", "REC-2025-001",
                                  "2025–01–15", "1234 5678-9012 3456", "Example Studio 12 345,67 $"])
def test_unicode_text_not_rewritten(text):
    assert mask_sensitive_text(text) == text
    assert scan_text(text) == []


def test_masks_keep_surrounding_unicode():
    text = "Café – SIN 123‑456‑789 – fin"
    assert mask_sensitive_text(text) == "Café – SIN ***-***-789 – fin"


def _xlsx(path: Path, cells: list[str], creator: str = "Example") -> Path:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    for i, value in enumerate(cells, start=1):
        ws.cell(row=i, column=1, value=value)
    ws.cell(row=1, column=2, value=123)
    ws.cell(row=1, column=3, value=456)
    wb.properties.creator = creator
    wb.save(path)
    return path


def test_xlsx_cells_and_properties_scanned(tmp_path: Path):
    from fisca_free.privacy import scan_paths

    _xlsx(tmp_path / "book.xlsx", ["SIN 123-456-789", "Client SecretClientCorp"], creator="SecretClientCorp")
    result = scan_paths([tmp_path], denylist=["SecretClientCorp"])
    rules = {(f.rule, f.file.split(":")[1].split("/")[0]) for f in result.findings}
    assert ("sin", "xl") in rules and ("denylist", "xl") in rules and ("denylist", "docProps") in rules
    assert result.complete and result.scanned == 1
    assert all("123-456" not in f.snippet and "SecretClientCorp" not in f.snippet for f in result.findings)


def test_xlsx_numeric_cells_do_not_merge_into_fake_numbers(tmp_path: Path):
    from fisca_free.privacy import scan_paths

    _xlsx(tmp_path / "nums.xlsx", ["123", "456", "789", "4111", "1111", "1111", "1111"])
    assert scan_paths([tmp_path]).clean


def test_workbook_from_quebec_example_scans_clean(tmp_path: Path):
    from fisca_free.cli import main
    from fisca_free.privacy import scan_paths

    root = Path(__file__).resolve().parent.parent / "examples" / "quebec_sole_prop"
    ws = tmp_path / "ws"
    ws.mkdir()
    for name in ("fisca-profile.json", "transactions.csv"):
        (ws / name).write_bytes((root / name).read_bytes())
    assert main(["workbook", str(ws), "--out", "review.xlsx"]) == 0
    result = scan_paths([ws / "review.xlsx"])
    assert result.clean, result.findings


def test_xlsx_decompressed_size_capped(tmp_path: Path, monkeypatch):
    import fisca_free.privacy as privacy

    _xlsx(tmp_path / "big.xlsx", ["x" * 5000])
    monkeypatch.setattr(privacy, "MAX_FILE_BYTES", 2000)
    result = privacy.scan_paths([tmp_path])
    assert [s.file for s in result.skipped] == ["big.xlsx"] and not result.clean


def test_broken_xlsx_is_skipped(tmp_path: Path):
    from fisca_free.privacy import scan_paths

    (tmp_path / "broken.xlsx").write_bytes(b"not a zip 123-456-789")
    result = scan_paths([tmp_path])
    assert [s.file for s in result.skipped] == ["broken.xlsx"] and not result.findings


def test_utf16_with_bom_scanned(tmp_path: Path):
    from fisca_free.privacy import scan_paths

    (tmp_path / "export.txt").write_bytes("date\tnote\n2025-01-01\tSIN 123-456-789\n".encode("utf-16"))
    result = scan_paths([tmp_path])
    assert {f.rule for f in result.findings} == {"sin"} and result.complete


def test_skipped_files_reported(tmp_path: Path, monkeypatch):
    import fisca_free.privacy as privacy

    (tmp_path / "photo.png").write_bytes(b"\x89PNG\x00\x00")
    (tmp_path / "blob").write_bytes(b"\x00\x01binary 123-456-789")
    (tmp_path / "notes").write_text("SIN 123-456-789\n")  # extensionless text is still scanned
    (tmp_path / "export.dat").write_text("card 4111 1111 1111 1111\n")
    (tmp_path / "big.csv").write_text("x" * 50)
    (tmp_path / ".DS_Store").write_bytes(b"\x00\x00\x00\x01Bud1")
    monkeypatch.setattr(privacy, "MAX_FILE_BYTES", 40)
    result = privacy.scan_paths([tmp_path])
    assert {s.file for s in result.skipped} == {"photo.png", "blob", "big.csv"}
    assert {(f.file, f.rule) for f in result.findings} == {("notes", "sin"), ("export.dat", "card_number")}
    assert not result.complete and not result.clean


def test_symlink_escape_reported_as_skipped(tmp_path: Path):
    from fisca_free.privacy import scan_paths

    outside = tmp_path / "outside.txt"
    outside.write_text("SIN 123-456-789\n")
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "link.txt").symlink_to(outside)
    result = scan_paths([ws])
    assert [s.file for s in result.skipped] == ["link.txt"] and result.findings == []


def test_scan_paths_multiple_roots_prefix_labels(tmp_path: Path):
    from fisca_free.privacy import scan_paths

    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "t.csv").write_text("SIN 123-456-789\n")
    result = scan_paths([tmp_path / "a", tmp_path / "b"])
    files = sorted(f.file for f in result.findings)
    assert len(files) == 2 and files[0].endswith("a/t.csv") and files[1].endswith("b/t.csv")
