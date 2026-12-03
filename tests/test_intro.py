import io
import json

import pytest

from fisca_free.intro import (
    HARNESS_HINTS,
    Style,
    WizardAborted,
    render_intro,
    run_intro_wizard,
    run_non_interactive,
    use_color,
)


def feeder(answers):
    it = iter(answers)

    def _input(prompt):
        try:
            return next(it)
        except StopIteration:
            raise EOFError

    return _input


def test_interactive_full_flow(workspace):
    out = io.StringIO()
    answers = ["y", "2", "2024", "1", "y", "n", "y", "n", "n", "claude"]
    profile = run_intro_wizard(workspace, input_fn=feeder(answers), out=out, color=False)
    assert profile.jurisdiction == "CA-ON" and profile.tax_year == 2024
    assert profile.gst_hst_qst_registered and profile.vehicle and not profile.home_office
    assert profile.harness == "claude"
    data = json.loads((workspace / "fisca-profile.json").read_text())
    assert data["disclaimer_accepted"] is True and data["schema_version"] == 1
    for d in ("inputs", "workbooks", "exports"):
        assert (workspace / d).is_dir()
    assert (workspace / "inputs" / "transactions.csv").read_text().startswith("date,description")
    text = out.getvalue()
    assert "NOT TAX ADVICE" in text and HARNESS_HINTS["claude"] in text
    assert "fisca workbook" in text and "\033[" not in text


def test_defaults_accepted_with_enter(workspace):
    answers = ["yes"] + [""] * 9
    profile = run_intro_wizard(workspace, input_fn=feeder(answers), out=io.StringIO(), color=False)
    assert profile.jurisdiction == "CA-QC" and profile.tax_year == 2025
    assert profile.filing_type == "sole_proprietor" and profile.harness == "standalone-cli"


def test_invalid_answers_reprompt(workspace):
    answers = ["y", "9", "CA-QC", "1999", "2019", "individual", "maybe", "n", "", "", "", "", "codex"]
    out = io.StringIO()
    profile = run_intro_wizard(workspace, input_fn=feeder(answers), out=out, color=False)
    assert profile.tax_year == 2019 and profile.filing_type == "individual" and profile.harness == "codex"
    assert "Please pick one" in out.getvalue()


def test_decline_disclaimer_writes_nothing(workspace):
    with pytest.raises(WizardAborted):
        run_intro_wizard(workspace, input_fn=feeder(["n"]), out=io.StringIO(), color=False)
    assert not (workspace / "fisca-profile.json").exists()


def test_eof_aborts(workspace):
    with pytest.raises(WizardAborted):
        run_intro_wizard(workspace, input_fn=feeder(["y", "1"]), out=io.StringIO(), color=False)


def test_ansi_when_color_enabled():
    assert "\033[" in render_intro(Style(True))
    assert "\033[" not in render_intro(Style(False))


def test_no_color_env(monkeypatch):
    class Tty(io.StringIO):
        def isatty(self):
            return True

    monkeypatch.delenv("NO_COLOR", raising=False)
    assert use_color(Tty()) is True
    monkeypatch.setenv("NO_COLOR", "1")
    assert use_color(Tty()) is False
    assert use_color(io.StringIO()) is False


def test_non_interactive(workspace):
    out = io.StringIO()
    p = run_non_interactive(workspace, jurisdiction="ca-on", tax_year=2025, registered=True, harness="gemini",
                            accept_disclaimer=True, out=out)
    assert p.jurisdiction == "CA-ON"
    assert json.loads((workspace / "fisca-profile.json").read_text())["harness"] == "gemini"
    assert "\033[" not in out.getvalue()


def test_non_interactive_requires_disclaimer(workspace):
    with pytest.raises(WizardAborted):
        run_non_interactive(workspace, jurisdiction="CA-QC", tax_year=2025, out=io.StringIO())


def test_non_interactive_rejects_bad_year(workspace):
    from fisca_free.jurisdictions.base import PluginError

    with pytest.raises(PluginError):
        run_non_interactive(workspace, jurisdiction="CA-ON", tax_year=2020, accept_disclaimer=True,
                            out=io.StringIO())


def test_existing_template_not_overwritten(workspace):
    (workspace / "inputs").mkdir()
    (workspace / "inputs" / "transactions.csv").write_text("mine\n")
    run_non_interactive(workspace, jurisdiction="CA-QC", tax_year=2025, accept_disclaimer=True, out=io.StringIO())
    assert (workspace / "inputs" / "transactions.csv").read_text() == "mine\n"
