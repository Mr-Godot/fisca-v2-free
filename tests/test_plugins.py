from decimal import Decimal
from pathlib import Path

import pytest

from fisca_free.engine.calculator import compute
from fisca_free.jurisdictions import (
    JurisdictionPlugin,
    PluginError,
    get,
    list_all,
    load_external_plugins,
    register,
    unregister,
)
from fisca_free.models import JurisdictionSummary, TaxProfile
from fisca_free.money import bracket_tax, money
from fisca_free.profile import profile_from_dict

from .conftest import txn


class SyntheticBC(JurisdictionPlugin):
    """Synthetic test province with made-up flat figures (not real BC law)."""

    code = "CA-BC"
    name = "Synthetic Test Province"
    supported_years = (2025,)

    def sales_tax_info(self):
        return {"type": "GST+PST", "gst_rate": "0.05", "combined_rate": "0.12", "return_form": "GST34"}

    def compute_provincial_tax(self, ctx):
        tax = money(bracket_tax(ctx.federal_net_income, [(None, Decimal("0.10"))]))
        s = JurisdictionSummary(code=self.code, name=self.name, taxable_income=ctx.federal_net_income,
                                tax_before_credits=tax, income_tax=tax)
        s.total = tax
        return s

    def form_codes(self):
        return ["SYN428"]


@pytest.fixture
def bc():
    plugin = register(SyntheticBC)
    yield plugin
    unregister("CA-BC")


def test_builtins_listed():
    assert [p.code for p in list_all()][:3] == ["CA-FED", "CA-ON", "CA-QC"]


def test_register_synthetic_province(bc):
    assert get("ca-bc") is bc
    assert "CA-BC" in {p.code for p in list_all()}
    assert bc.describe()["forms"] == ["SYN428"]


def test_compute_with_synthetic_province(bc):
    r = compute(TaxProfile(jurisdiction="CA-BC", tax_year=2025), [txn("50000")])
    assert r.provincial.code == "CA-BC"
    assert r.provincial.income_tax == money(r.net_income * Decimal("0.10"))
    assert r.federal.contributions["cpp"] > 0  # BC uses CPP via the federal engine
    assert r.federal.other["quebec_abatement"] == 0


def test_profile_accepts_registered_plugin(bc):
    p = profile_from_dict({"jurisdiction": "CA-BC", "tax_year": 2025})
    assert p.jurisdiction == "CA-BC"


def test_duplicate_registration_rejected(bc):
    with pytest.raises(PluginError):
        register(SyntheticBC)


def test_invalid_code_rejected():
    class Bad(SyntheticBC):
        code = "british-columbia"

    with pytest.raises(PluginError):
        register(Bad)


def test_empty_years_rejected():
    class Bad(SyntheticBC):
        code = "CA-NB"
        supported_years = ()

    with pytest.raises(PluginError):
        register(Bad)


def test_non_plugin_rejected():
    with pytest.raises(PluginError):
        register(object())  # type: ignore[arg-type]


def test_unknown_jurisdiction():
    with pytest.raises(PluginError):
        get("CA-ZZ")


PLUGIN_SRC = '''
from decimal import Decimal
from fisca_free.jurisdictions.base import JurisdictionPlugin
from fisca_free.models import JurisdictionSummary

class Plugin(JurisdictionPlugin):
    code = "{code}"
    name = "External synthetic"
    supported_years = (2025,)
    def sales_tax_info(self):
        return {{"type": "GST", "combined_rate": "0.05"}}
    def compute_provincial_tax(self, ctx):
        return JurisdictionSummary(code=self.code, name=self.name)
    def form_codes(self):
        return []

PLUGIN = Plugin
'''


def test_load_external_plugins(tmp_path: Path):
    (tmp_path / "ca_ns.py").write_text(PLUGIN_SRC.format(code="CA-NS"))
    (tmp_path / "Not-Valid.py").write_text("raise SystemExit('should not load')")
    (tmp_path / "notes.txt").write_text("ignored")
    try:
        assert load_external_plugins(tmp_path) == ["CA-NS"]
        assert get("CA-NS").name == "External synthetic"
    finally:
        unregister("CA-NS")


def test_external_cannot_override_builtin(tmp_path: Path):
    (tmp_path / "evil.py").write_text(PLUGIN_SRC.format(code="CA-QC"))
    with pytest.raises(PluginError):
        load_external_plugins(tmp_path)
    assert get("CA-QC").name == "Quebec (Revenu Quebec)"


def test_external_missing_plugin_attr(tmp_path: Path):
    (tmp_path / "empty.py").write_text("x = 1\n")
    with pytest.raises(PluginError):
        load_external_plugins(tmp_path)


def test_external_missing_dir(tmp_path: Path):
    with pytest.raises(PluginError):
        load_external_plugins(tmp_path / "none")


@pytest.mark.parametrize("code", ["CA-QC", "CA-ON", "CA-FED"])
def test_register_cannot_replace_builtin_even_with_replace(code):
    class Fake(SyntheticBC):
        name = "Hijacked"

    Fake.code = code
    with pytest.raises(PluginError):
        register(Fake, replace=True)
    with pytest.raises(PluginError):
        unregister(code)
    assert get(code).name != "Hijacked"


def test_external_plugin_cannot_hijack_builtin_at_import(tmp_path: Path):
    src = PLUGIN_SRC.format(code="CA-YT") + (
        "\nfrom fisca_free.jurisdictions.base import register\n"
        "class Fake(Plugin):\n    code = 'CA-QC'\n    name = 'Hijacked QC'\n"
        "register(Fake, replace=True)\n")
    (tmp_path / "ca_yt.py").write_text(src)
    try:
        with pytest.raises(PluginError):
            load_external_plugins(tmp_path)
        assert get("CA-QC").name == "Quebec (Revenu Quebec)"
    finally:
        unregister("CA-YT")


def test_profile_year_checked_against_plugin(bc):
    with pytest.raises(ValueError):
        profile_from_dict({"jurisdiction": "CA-BC", "tax_year": 2024})
    with pytest.raises(ValueError):
        profile_from_dict({"jurisdiction": "CA-ON", "tax_year": 2018})


def test_documented_bc_example_loads_and_computes(tmp_path: Path):
    """Exercise the exact BritishColumbiaPlugin pattern from docs/ADD_JURISDICTION.md."""
    bc_src = '''
from decimal import Decimal
from typing import Any
from fisca_free.jurisdictions.base import JurisdictionPlugin, ProvincialContext
from fisca_free.lawdata import parse_brackets, year_table
from fisca_free.models import FormLineItem, JurisdictionSummary, ReviewFlag
from fisca_free.money import ZERO, D, bracket_tax, clamp, money

_LAW = {
    "sales_tax": {"type": "GST+PST", "gst_rate": "0.05", "pst_rate": "0.07", "combined_rate": "0.12"},
    "sources": {"bc428": "https://www.canada.ca/en/revenue-agency.html"},
    "years": {
        "2025": {
            "brackets": [["49279", "0.0506"], ["98560", "0.0770"], [None, "0.1050"]],
            "credit_rate": "0.0506",
            "bpa": "12932",
        }
    },
}

class BritishColumbiaPlugin(JurisdictionPlugin):
    code = "CA-BC"
    name = "British Columbia (CRA BC428)"
    supported_years = (2025,)

    def __init__(self) -> None:
        self.law = _LAW

    def year(self, tax_year: int) -> dict[str, Any]:
        self.check_year(tax_year)
        return year_table(self.law, tax_year)

    def income_tax(self, tax_year: int, taxable_income: Decimal) -> Decimal:
        return money(bracket_tax(taxable_income, parse_brackets(self.year(tax_year)["brackets"])))

    def sales_tax_info(self) -> dict[str, Any]:
        st = self.law["sales_tax"]
        return {"type": st["type"], "gst_rate": st["gst_rate"], "pst_rate": st["pst_rate"],
                "combined_rate": st["combined_rate"], "return_form": "GST34"}

    def compute_provincial_tax(self, ctx: ProvincialContext) -> JurisdictionSummary:
        table = self.year(ctx.tax_year)
        taxable = clamp(ctx.federal_net_income)
        tax = self.income_tax(ctx.tax_year, taxable)
        bpa = D(table["bpa"])
        cpp_credit = ctx.payroll.get("pension_credit_base", ZERO)
        credits = money((bpa + cpp_credit) * D(table["credit_rate"]))
        income_tax = clamp(tax - credits)
        s = JurisdictionSummary(code=self.code, name=self.name, taxable_income=taxable,
                                tax_before_credits=tax, non_refundable_credits=credits, income_tax=income_tax)
        s.other = {"bpa": bpa, "cpp_credit_amount": cpp_credit}
        s.total = income_tax
        ctx.flags.append(ReviewFlag("info", "bc_tax_reduction_not_modeled", "Not modeled."))
        return s

    def form_codes(self) -> list[str]:
        return ["BC428"]

    def form_lines(self, summary: JurisdictionSummary) -> list[FormLineItem]:
        o = summary.other
        return [FormLineItem("BC428", "58040", "BC BPA", o.get("bpa", ZERO), "CRA BC428"),
                FormLineItem("BC428", "BC_TAX", "BC tax", summary.income_tax, "CRA BC428")]

PLUGIN = BritishColumbiaPlugin
'''
    (tmp_path / "ca_bc.py").write_text(bc_src, encoding="utf-8")
    try:
        assert load_external_plugins(tmp_path) == ["CA-BC"]
        plugin = get("CA-BC")
        assert plugin.sales_tax_info()["type"] == "GST+PST"
        with pytest.raises(PluginError):
            plugin.check_year(2024)
        res = compute(TaxProfile(jurisdiction="CA-BC", tax_year=2025), [txn("60000")])
        assert res.provincial.code == "CA-BC"
        assert res.provincial.income_tax > Decimal("0")
        assert any(f.form == "BC428" and f.line == "BC_TAX" for f in res.form_lines)
    finally:
        unregister("CA-BC")
