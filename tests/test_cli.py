import json
import subprocess
import sys
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from fisca_free.cli import main

from .conftest import write_csv, write_profile


def run(capsys, *argv):
    code = main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_no_args_non_tty_prints_help(capsys, monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False, raising=False)
    code, out, _ = run(capsys)
    assert code == 0 and "privacy-scan" in out


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert "2.0.0" in capsys.readouterr().out


def test_jurisdictions_json(capsys):
    code, out, _ = run(capsys, "jurisdictions", "--json")
    data = json.loads(out)
    codes = {j["code"] for j in data["jurisdictions"]}
    assert code == 0 and {"CA-FED", "CA-QC", "CA-ON"} <= codes


def test_jurisdictions_text(capsys):
    code, out, _ = run(capsys, "jurisdictions")
    assert code == 0 and "CA-QC" in out and "0.14975" in out


def test_forms_filtered(capsys):
    code, out, _ = run(capsys, "forms", "--jurisdiction", "CA-QC", "--json")
    forms = {f["code"] for f in json.loads(out)["forms"]}
    assert "TP-80" in forms and "T1" in forms and "ON428" not in forms


def test_forms_text_has_urls(capsys):
    code, out, _ = run(capsys, "forms")
    assert code == 0 and "https://www.revenuquebec.ca" in out


def test_init_non_interactive_json(capsys, workspace):
    code, out, _ = run(capsys, "init", "--workspace", str(workspace), "--non-interactive", "--jurisdiction",
                       "CA-ON", "--tax-year", "2025", "--registered", "--accept-disclaimer", "--json")
    data = json.loads(out)
    assert code == 0 and data["profile"]["jurisdiction"] == "CA-ON"
    assert data["profile"]["gst_hst_qst_registered"] is True
    assert (workspace / "fisca-profile.json").exists()


def test_init_without_disclaimer_fails(capsys, workspace):
    code, _, err = run(capsys, "init", "--workspace", str(workspace), "--non-interactive")
    assert code == 2 and "accept-disclaimer" in err


def test_compute_json_round_trip(capsys, sample_workspace):
    code, out, _ = run(capsys, "compute", "--workspace", str(sample_workspace), "--transactions",
                       "transactions.csv", "--json")
    data = json.loads(out)
    assert code == 0
    assert data["jurisdiction"] == "CA-QC" and data["tax_year"] == 2025
    assert Decimal(data["net_business_income"]) == Decimal("48700.00")
    assert "NOT TAX ADVICE" in data["disclaimer"]
    assert isinstance(data["total_payable"], str)
    assert any(li["form"] == "TP-1" for li in data["form_lines"])
    assert Decimal(data["total_payable"]) == (Decimal(data["federal"]["total"])
                                              + Decimal(data["provincial"]["total"]))


def test_compute_text(capsys, sample_workspace):
    code, out, _ = run(capsys, "compute", "--workspace", str(sample_workspace), "--transactions",
                       "transactions.csv")
    assert code == 0 and "Total payable" in out and "NOT TAX ADVICE" in out


def test_compute_path_traversal(capsys, sample_workspace):
    code, _, err = run(capsys, "compute", "--workspace", str(sample_workspace), "--transactions", "../x.csv")
    assert code == 2 and "escapes" in err


def test_compute_missing_profile(capsys, workspace):
    write_csv(workspace, "")
    code, _, err = run(capsys, "compute", "--workspace", str(workspace), "--transactions", "transactions.csv")
    assert code == 2 and "fisca init" in err


def test_workbook_command(capsys, sample_workspace):
    code, out, _ = run(capsys, "workbook", "--workspace", str(sample_workspace), "--transactions",
                       "transactions.csv", "--out", "workbooks/review.xlsx", "--json")
    assert code == 0 and json.loads(out)["workbook"] == "workbooks/review.xlsx"
    wb = load_workbook(sample_workspace / "workbooks" / "review.xlsx")
    assert "SUMMARY" in wb.sheetnames


def test_workbook_out_traversal(capsys, sample_workspace):
    code, _, _ = run(capsys, "workbook", "--workspace", str(sample_workspace), "--transactions",
                     "transactions.csv", "--out", "../../evil.xlsx")
    assert code == 2
    assert not (sample_workspace.parent / "evil.xlsx").exists()


def test_check_ok_with_warnings(capsys, sample_workspace):
    code, out, _ = run(capsys, "check", "--workspace", str(sample_workspace), "--transactions",
                       "transactions.csv", "--json")
    data = json.loads(out)
    assert code == 0 and data["ok"] is True and data["transactions"] == 3


def test_check_errors_exit_1(capsys, workspace):
    write_profile(workspace)
    write_csv(workspace, "2025-99-01,Bad date,10,income,sales,CAD,,1,,,,,\n"
                         "2025-01-01,Card 4111 1111 1111 1111,10,expense,software,CAD,,1,,,,,\n")
    code, out, _ = run(capsys, "check", "--workspace", str(workspace), "--transactions", "transactions.csv")
    assert code == 1 and "invalid_row" in out and "missing_receipt" in out
    assert "4111 1111" not in out


def test_privacy_scan_clean(capsys, workspace):
    (workspace / "a.md").write_text("All good, Example Studio 2025-01-01 $1,000.00\n")
    code, out, _ = run(capsys, "privacy-scan", str(workspace))
    assert code == 0 and "clean" in out


def test_privacy_scan_hits_exit_1(capsys, workspace):
    (workspace / "a.csv").write_text("SIN 123 456 789\n")
    code, out, _ = run(capsys, "privacy-scan", str(workspace), "--json")
    data = json.loads(out)
    assert code == 1 and data["clean"] is False
    assert data["findings"][0]["rule"] == "sin" and "123 456" not in out


def test_privacy_scan_denylist(capsys, workspace, tmp_path):
    (workspace / "a.txt").write_text("Contact Alex Example\n")
    deny = tmp_path / "deny.txt"
    deny.write_text("# private names\nAlex Example\n")
    code, out, _ = run(capsys, "privacy-scan", str(workspace), "--denylist", str(deny))
    assert code == 1 and "denylist" in out and "Alex Example" not in out


def test_privacy_scan_missing_path(capsys, tmp_path):
    code, _, _ = run(capsys, "privacy-scan", str(tmp_path / "nope"))
    assert code == 2


def test_doctor(capsys):
    code, out, _ = run(capsys, "doctor", "--json")
    data = json.loads(out)
    assert code == 0 and data["ok"] is True
    assert {c["check"] for c in data["checks"]} >= {"python", "openpyxl", "law_tables", "privacy_masking"}


def test_module_entry_point(sample_workspace):
    proc = subprocess.run([sys.executable, "-m", "fisca_free", "jurisdictions", "--json"],
                          capture_output=True, text=True, check=False)
    assert proc.returncode == 0 and "CA-QC" in proc.stdout


def test_every_json_output_has_disclaimer(capsys, workspace):
    (workspace / "a.md").write_text("ok\n")
    for argv in (["jurisdictions", "--json"], ["forms", "--json"], ["doctor", "--json"],
                 ["privacy-scan", str(workspace), "--json"]):
        run_out = run(capsys, *argv)[1]
        assert "NOT TAX ADVICE" in json.loads(run_out)["disclaimer"], argv


def test_plugins_flag_loads_external_dir(capsys, tmp_path):
    from fisca_free.jurisdictions import unregister

    from .test_plugins import PLUGIN_SRC

    (tmp_path / "ca_pe.py").write_text(PLUGIN_SRC.format(code="CA-PE"))
    try:
        code, out, _ = run(capsys, "--plugins", str(tmp_path), "jurisdictions", "--json")
        assert code == 0 and "CA-PE" in {j["code"] for j in json.loads(out)["jurisdictions"]}
    finally:
        unregister("CA-PE")
