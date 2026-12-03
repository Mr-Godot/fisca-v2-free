# Adding a province or territory

This guide shows how to add a Canadian province or territory, such as British Columbia (`CA-BC`), Alberta (`CA-AB`), Nova Scotia (`CA-NS`), Manitoba (`CA-MB`), or Saskatchewan (`CA-SK`). It walks through a complete British Columbia example and lists every test and source check a pull request needs.

> **Golden rule:** every number must come from a primary government source, with its URL recorded in the data file. No blogs, calculators, forums, or AI model memory. A wrong rate in a tax tool hurts real people.

## Contents

1. [How jurisdictions fit together](#1-how-jurisdictions-fit-together)
2. [The `JurisdictionPlugin` contract](#2-the-jurisdictionplugin-contract)
3. [Law table schema: `ca_<prov>.json`](#3-law-table-schema-ca_provjson)
4. [Forms catalog schema: `catalog.json`](#4-forms-catalog-schema-catalogjson)
5. [Worked example: British Columbia](#5-worked-example-british-columbia-ca-bc)
6. [Notes for Alberta and Nova Scotia](#6-notes-for-alberta-and-nova-scotia)
7. [Required unit tests](#7-required-unit-tests)
8. [Primary-source verification rules](#8-primary-source-verification-rules)
9. [Pull request checklist](#9-pull-request-checklist)

## 1. How jurisdictions fit together

Every taxpayer gets the **federal** calculation (`CA-FED`): T1, T2125, CPP/CPP2 through Schedule 8, and GST/HST. A **provincial plugin** adds:

- Provincial income tax (the province's 428 form, or TP-1 for Quebec).
- Provincial surtaxes and premiums (for example the Ontario surtax and Ontario Health Premium).
- The provincial sales tax regime (HST, GST + PST, GST + QST, or GST only).
- Any provincial changes to the business statement (Quebec changes home office and meals rules on TP-80).
- Any federal adjustment (Quebec residents get the 16.5% federal abatement).
- Any replacement for federal programs (Quebec uses QPP and QPIP instead of CPP).

Provinces other than Quebec use CRA forms and the federal CPP, so most new plugins are small: brackets, credits, extra levies, and sales tax.

| # | File | Role | Who edits it |
|---|---|---|---|
| 1 | `fisca_free/jurisdictions/base.py` | `JurisdictionPlugin` contract, registry (`register`, `_ensure_builtins`), and `--plugins DIR` loader | Core maintainers (or one line in `_ensure_builtins()` for built-in PRs) |
| 2 | `fisca_free/jurisdictions/ca_<prov>.py` | Your plugin (`JurisdictionPlugin` subclass) | You |
| 3 | `fisca_free/data/laws/ca_<prov>.json` | Statutory values with sources | You |
| 4 | `fisca_free/data/forms/catalog.json` | Form codes, key lines, official URLs | You (append entries) |
| 5 | `tests/test_<prov>.py` (or `tests/test_plugins.py`) | Unit tests | You |
| 6 | `README.md`, `SKILL.md`, `docs/LAWS_AND_FORMS.md` | Supported jurisdiction tables | You |

## 2. The `JurisdictionPlugin` contract

The contract lives in `fisca_free/jurisdictions/base.py`, with shared dataclasses in `fisca_free/models.py` and helpers in `fisca_free/money.py` and `fisca_free/lawdata.py`.

```python
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from fisca_free.models import FormLineItem, JurisdictionSummary, ReviewFlag
from fisca_free.money import ZERO


class PluginError(ValueError):
    """Raised for invalid, unsupported-year, or conflicting jurisdiction plugins."""


@dataclass
class BusinessFigures:
    """Inputs a provincial plugin may adjust (all full-year CAD amounts)."""

    gross_sales: Decimal = ZERO
    meals_total: Decimal = ZERO
    meals_federal_deduction: Decimal = ZERO
    home_office: Any = None
    home_office_federal_deduction: Decimal = ZERO
    net_business_income_federal: Decimal = ZERO
    extras: dict[str, Any] = field(default_factory=dict)


@dataclass
class ProvincialContext:
    """Everything a provincial plugin needs to compute provincial tax."""

    tax_year: int
    net_business_income: Decimal
    other_income: Decimal
    payroll: dict[str, Decimal]
    federal_net_income: Decimal
    flags: list[ReviewFlag] = field(default_factory=list)


class JurisdictionPlugin(ABC):
    """A province, territory or federal engine."""

    code: str = ""                     # e.g. "CA-BC" (matches ^CA-[A-Z]{2,3}$)
    name: str = ""                     # e.g. "British Columbia (CRA BC428)"
    supported_years: tuple[int, ...] = ()
    is_federal: bool = False
    replaces_cpp: bool = False         # True only when the province runs its own pension plan (Quebec QPP)
    federal_abatement_rate: Decimal = ZERO

    # Every plugin implements these three abstract methods
    @abstractmethod
    def sales_tax_info(self) -> dict[str, Any]:
        """Return the sales tax regime: type, rates and return form."""

    @abstractmethod
    def compute_provincial_tax(self, ctx: ProvincialContext) -> JurisdictionSummary:
        """Compute provincial income tax and provincial-only contributions."""

    @abstractmethod
    def form_codes(self) -> list[str]:
        """Official form codes used by this jurisdiction (e.g. ['BC428'])."""

    # Optional hooks. The defaults change nothing.
    def compute_payroll_contributions(self, tax_year: int, self_employment_income: Decimal) -> dict[str, Decimal]:
        """Return empty dict to use federal CPP/CPP2 (Quebec overrides for QPP/QPIP)."""
        return {}

    def business_expense_adjustments(self, tax_year: int, figures: BusinessFigures) -> dict[str, Decimal]:
        """Return provincial adjustments to business income (Quebec overrides for TP-80)."""
        return {}

    def form_lines(self, summary: JurisdictionSummary) -> list[FormLineItem]:
        return []

    def sources(self) -> dict[str, str]:
        return {}

    # Provided by the base class
    def check_year(self, tax_year: int) -> None: ...    # raises PluginError
    def describe(self) -> dict[str, Any]: ...
```

Contract rules:

- **Money is `Decimal`.** Parse every JSON value with `D(str_value)` from `fisca_free.money`. Never use `float`.
- **Rounding** uses `money()` (`ROUND_HALF_UP` to the cent) where the official form rounds.
- **Pure functions.** No network or clock access inside calculations. Load static JSON with `load_law("ca_<prov>")` from `fisca_free.lawdata`.
- **No silent fallback.** Always call `self.check_year(tax_year)` so an unverified year raises `PluginError`. Never reuse another year's numbers.
- **Explain your lines.** Every `FormLineItem` returned by `form_lines(summary)` must map to a line in `fisca_free/data/forms/catalog.json`.

### Two ways to register a plugin

1. **External plugin directory (no edits to core package):** place a lowercase `.py` file (under 256 KB) in a local folder and export `PLUGIN = BritishColumbiaPlugin` (subclass or instance). Run `fisca --plugins /path/to/plugins jurisdictions` or `fisca --plugins /path/to/plugins compute ./workspace`. Built-in codes (`CA-FED`, `CA-QC`, `CA-ON`) can never be replaced.
2. **Built-in contribution (pull request):** add your plugin class to `_ensure_builtins()` (and `BUILTIN_CODES` if it becomes a built-in) in `fisca_free/jurisdictions/base.py`, or call `register(BritishColumbiaPlugin)` in Python code/tests.

`fisca jurisdictions` calls `list_all()`, so registered codes and years appear automatically.

## 3. Law table schema: `ca_<prov>.json`

Follow the shape of the existing `ca_on.json`. All numbers are **strings** so they load exactly as `Decimal`.

| # | Key | Type | Required | Meaning |
|---|---|---|---|---|
| 1 | `jurisdiction` | string | Yes | Code, for example `"CA-BC"` |
| 2 | `name` | string | Yes | Human name with the form, for example `"British Columbia (CRA BC428)"` |
| 3 | `currency` | string | Yes | Always `"CAD"` |
| 4 | `sales_tax` | object | Yes | `type` plus the rates for that regime (see below) |
| 5 | `federal_abatement_rate` | string | Yes | `"0"` everywhere except Quebec |
| 6 | `sources` | object | Yes | One entry per topic: `"Title, https://official.url"` |
| 7 | `years` | object | Yes | Keys are years as strings (`"2025"`) |
| 8 | `years.<y>.brackets` | array | Yes | `[upper_bound, rate]` pairs in ascending order; the last upper bound is `null` |
| 9 | `years.<y>.credit_rate` | string | Yes | Rate for non-refundable credits (usually the lowest bracket rate) |
| 10 | `years.<y>.bpa` | string | Yes | Provincial basic personal amount |
| 11 | `years.<y>.surtax` | object | No | Thresholds and rates, if the province has a surtax |
| 12 | other top-level keys | any | No | Province-specific levies (for example `ohp_tiers` in Ontario) |

Sales tax shapes:

| # | `type` | Required keys |
|---|---|---|
| 1 | `"GST"` | `gst_rate` |
| 2 | `"HST"` | `hst_rate`, `combined_rate` |
| 3 | `"GST+PST"` | `gst_rate`, `pst_rate`, `combined_rate`, `pst_recoverable` (`false`) |
| 4 | `"GST+QST"` | `gst_rate`, `qst_rate`, `combined_rate` |

JSON Schema (draft 2020-12) for validation in tests:

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "fisca provincial law table",
  "type": "object",
  "required": ["jurisdiction", "name", "currency", "sales_tax", "federal_abatement_rate", "sources", "years"],
  "properties": {
    "jurisdiction": { "type": "string", "pattern": "^CA-[A-Z]{2}$" },
    "name": { "type": "string" },
    "currency": { "const": "CAD" },
    "federal_abatement_rate": { "$ref": "#/$defs/decimal" },
    "sales_tax": {
      "type": "object",
      "required": ["type"],
      "properties": {
        "type": { "enum": ["GST", "HST", "GST+PST", "GST+QST"] },
        "gst_rate": { "$ref": "#/$defs/decimal" },
        "hst_rate": { "$ref": "#/$defs/decimal" },
        "pst_rate": { "$ref": "#/$defs/decimal" },
        "qst_rate": { "$ref": "#/$defs/decimal" },
        "combined_rate": { "$ref": "#/$defs/decimal" },
        "pst_recoverable": { "type": "boolean" }
      }
    },
    "sources": {
      "type": "object",
      "minProperties": 1,
      "additionalProperties": { "type": "string", "pattern": "https://" }
    },
    "years": {
      "type": "object",
      "minProperties": 1,
      "propertyNames": { "pattern": "^20[0-9]{2}$" },
      "additionalProperties": {
        "type": "object",
        "required": ["brackets", "credit_rate", "bpa"],
        "properties": {
          "brackets": {
            "type": "array",
            "minItems": 1,
            "items": {
              "type": "array",
              "prefixItems": [
                { "oneOf": [{ "$ref": "#/$defs/decimal" }, { "type": "null" }] },
                { "$ref": "#/$defs/decimal" }
              ],
              "minItems": 2,
              "maxItems": 2
            }
          },
          "credit_rate": { "$ref": "#/$defs/decimal" },
          "bpa": { "$ref": "#/$defs/decimal" }
        }
      }
    }
  },
  "$defs": {
    "decimal": { "type": "string", "pattern": "^[0-9]+(\\.[0-9]+)?$" }
  }
}
```

A schema cannot check everything. Tests must also confirm that brackets ascend, only the last bound is `null`, and every rate is between 0 and 1.

## 4. Forms catalog schema: `catalog.json`

Append one object per form to the `forms` array in `fisca_free/data/forms/catalog.json`. Do not reorder or edit other entries.

| # | Key | Type | Meaning |
|---|---|---|---|
| 1 | `code` | string | Form code, unique in the catalog (for example `"BC428"`) |
| 2 | `jurisdiction` | string | Plugin code (`"CA-BC"`) |
| 3 | `authority` | string | Who publishes it (`"CRA / British Columbia"`) |
| 4 | `title` | string | Official title |
| 5 | `official_url` | string | `https://` link on an official domain (section 8) |
| 6 | `key_lines` | object | Line number (or a stable key such as `"OHP"`) mapped to a short description |

Use the official line number when it exists. When a form has no numbered line for a value, use a short uppercase key, as `ON428` does with `"OHP"`.

## 5. Worked example: British Columbia (`CA-BC`)

British Columbia uses CRA form BC428 for income tax, GST (5%) plus its own PST (7%), and federal CPP/CPP2. There is no surtax and no health premium, so the plugin is small.

> The numbers below show the method for the 2025 tax year. **Re-verify every value against the 2025 BC428 form and the BC government tax rates page before you commit.** If anything differs, the official publication wins.

### Step 1: collect primary sources

| # | Value | Primary source |
|---|---|---|
| 1 | Brackets, rates, BPA | BC428 in the 2025 tax package: <https://www.canada.ca/en/revenue-agency/services/forms-publications/tax-packages-years.html> |
| 2 | Rates cross-check | BC personal income tax rates: <https://www2.gov.bc.ca/gov/content/taxes/income-taxes/personal/tax-rates> |
| 3 | PST rate and rules | BC PST: <https://www2.gov.bc.ca/gov/content/taxes/sales-taxes/pst> |
| 4 | GST rate | CRA GST/HST rates: <https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/gst-hst-businesses/charge-collect-which-rate.html> |
| 5 | CPP/CPP2 | Already in `ca_federal.json`; nothing to add |

### Step 2: write `fisca_free/data/laws/ca_bc.json`

```json
{
  "jurisdiction": "CA-BC",
  "name": "British Columbia (CRA BC428)",
  "currency": "CAD",
  "sales_tax": {
    "type": "GST+PST",
    "gst_rate": "0.05",
    "pst_rate": "0.07",
    "combined_rate": "0.12",
    "pst_recoverable": false
  },
  "federal_abatement_rate": "0",
  "sources": {
    "bc428": "CRA Form BC428 British Columbia Tax (5010-C), https://www.canada.ca/en/revenue-agency/services/forms-publications/tax-packages-years.html",
    "rates": "Government of British Columbia, Personal income tax rates, https://www2.gov.bc.ca/gov/content/taxes/income-taxes/personal/tax-rates",
    "pst": "Government of British Columbia, Provincial sales tax (PST), https://www2.gov.bc.ca/gov/content/taxes/sales-taxes/pst"
  },
  "years": {
    "2025": {
      "brackets": [
        ["49279", "0.0506"],
        ["98560", "0.077"],
        ["113158", "0.105"],
        ["137407", "0.1229"],
        ["186306", "0.147"],
        ["259829", "0.168"],
        [null, "0.205"]
      ],
      "credit_rate": "0.0506",
      "bpa": "12932"
    }
  }
}
```

Add earlier years one at a time, each from its own year's BC428. Do not index or extrapolate.

### Step 3: write the plugin `fisca_free/jurisdictions/ca_bc.py`

Follow the exact structure of `fisca_free/jurisdictions/ca_on.py`:

```python
from __future__ import annotations

from decimal import Decimal
from typing import Any

from fisca_free.jurisdictions.base import JurisdictionPlugin, ProvincialContext
from fisca_free.lawdata import load_law, parse_brackets, year_table
from fisca_free.models import FormLineItem, JurisdictionSummary, ReviewFlag
from fisca_free.money import ZERO, D, bracket_tax, clamp, money


class BritishColumbiaPlugin(JurisdictionPlugin):
    code = "CA-BC"
    name = "British Columbia (CRA BC428)"
    supported_years = (2025,)

    def __init__(self, law: dict[str, Any] | None = None) -> None:
        self.law = law if law is not None else load_law("ca_bc")

    def year(self, tax_year: int) -> dict[str, Any]:
        self.check_year(tax_year)
        return year_table(self.law, tax_year)

    def income_tax(self, tax_year: int, taxable_income: Decimal) -> Decimal:
        return money(bracket_tax(taxable_income, parse_brackets(self.year(tax_year)["brackets"])))

    def sales_tax_info(self) -> dict[str, Any]:
        st = self.law["sales_tax"]
        return {
            "type": st["type"],
            "gst_rate": st["gst_rate"],
            "pst_rate": st["pst_rate"],
            "combined_rate": st["combined_rate"],
            "return_form": "GST34",
        }

    def compute_provincial_tax(self, ctx: ProvincialContext) -> JurisdictionSummary:
        y = ctx.tax_year
        table = self.year(y)
        taxable = clamp(ctx.federal_net_income)
        tax = self.income_tax(y, taxable)
        bpa = D(table["bpa"])
        cpp_credit_amount = ctx.payroll.get("pension_credit_base", ZERO)
        credits = money((bpa + cpp_credit_amount) * D(table["credit_rate"]))
        income_tax = clamp(tax - credits)
        summary = JurisdictionSummary(
            code=self.code,
            name=self.name,
            taxable_income=taxable,
            tax_before_credits=tax,
            non_refundable_credits=credits,
            income_tax=income_tax,
        )
        summary.other = {"bpa": bpa, "cpp_credit_amount": cpp_credit_amount}
        summary.total = income_tax
        ctx.flags.append(ReviewFlag(
            "info",
            "bc_tax_reduction_not_modeled",
            "BC tax reduction credit (BC428 Part C) is not modeled; low-income filers may owe less.",
        ))
        return summary

    def form_codes(self) -> list[str]:
        return ["BC428"]

    def form_lines(self, summary: JurisdictionSummary) -> list[FormLineItem]:
        src = "CRA BC428 (5010-C)"
        o = summary.other
        return [
            FormLineItem("BC428", "58040", "British Columbia basic personal amount", o.get("bpa", ZERO), src),
            FormLineItem("BC428", "58280", "CPP contributions on self-employment income (credit amount)",
                         o.get("cpp_credit_amount", ZERO), src),
            FormLineItem("BC428", "BC_TAX", "British Columbia tax after non-refundable credits",
                         summary.income_tax, src),
        ]

    def sources(self) -> dict[str, str]:
        return dict(self.law.get("sources", {}))


# Required when loading this file through `fisca --plugins DIR`:
PLUGIN = BritishColumbiaPlugin
```

This sketch covers brackets and the main credits. Before you call BC "supported", also review the BC tax reduction credit and any other BC428 credits that apply to a sole proprietor, and either implement them or add an `info` `ReviewFlag` explaining what is not modeled.

### Step 4: add the form to `catalog.json`

```json
{
  "code": "BC428",
  "jurisdiction": "CA-BC",
  "authority": "CRA / British Columbia",
  "title": "British Columbia Tax (Form 5010-C)",
  "official_url": "https://www.canada.ca/en/revenue-agency/services/forms-publications/tax-packages-years.html",
  "key_lines": {
    "58040": "British Columbia basic personal amount",
    "BC_TAX": "British Columbia tax on taxable income (7 brackets) less non-refundable credits",
    "PST": "PST paid on business purchases is part of the expense cost (not recoverable)"
  }
}
```

Confirm each line number on the actual BC428 for the year. If a line number is not certain, use a stable uppercase key instead.

### Step 5: sales tax behaviour

- Revenue rows: collect GST at 5%. Charge PST only if the business sells taxable goods or services and is registered for PST (many consulting services are not PST-taxable; check the PST rules).
- Expense rows: GST paid is an input tax credit on GST34. **PST paid is not recoverable**, so the engine adds it to the expense amount.
- CPP and CPP2 come from the federal calculation. Do not override `compute_payroll_contributions` or set `replaces_cpp = True`.

### Step 6: register, test, document

1. For external use, export `PLUGIN = BritishColumbiaPlugin` and load the folder with `fisca --plugins DIR`. For a built-in PR, register `BritishColumbiaPlugin` in `_ensure_builtins()` in `fisca_free/jurisdictions/base.py`.
2. Write the tests in section 7.
3. Add `CA-BC` to the jurisdiction tables in `README.md`, `SKILL.md`, and `docs/LAWS_AND_FORMS.md`.
4. Run `python3 -m pytest` and `fisca jurisdictions` (or `fisca --plugins DIR jurisdictions`) and confirm `CA-BC 2025` appears.
5. Optionally add a synthetic `examples/bc_sole_prop/` with the "Alex Example" persona.

## 6. Notes for Alberta and Nova Scotia

### Alberta (`CA-AB`)

- Sales tax: `"type": "GST"` with `gst_rate` `"0.05"`. Alberta has no provincial sales tax.
- Income tax: form AB428. Alberta's basic personal amount is much higher than other provinces', so credits matter.
- Alberta added a new lowest bracket starting with the 2025 tax year. Do not copy 2024 brackets forward; read AB428 for each year.
- No surtax or health premium. CPP/CPP2 come from the federal calculation.

### Nova Scotia (`CA-NS`)

- Sales tax: HST. The Nova Scotia HST rate **changed during 2025** (from 15% to 14% on April 1, 2025). A single `hst_rate` per file cannot express that, so propose an effective-dated shape in your pull request, for example:

  ```json
  "sales_tax": {
    "type": "HST",
    "history": [
      { "from": "2025-04-01", "hst_rate": "0.14" },
      { "from": "2010-07-01", "hst_rate": "0.15" }
    ]
  }
  ```

  The engine would then select the rate by transaction date. Coordinate this change with the core maintainers, because it touches the shared engine.
- Income tax: form NS428. Nova Scotia started indexing its brackets and basic personal amount for 2025 after many years of fixed amounts, so verify each year separately. Review the low-income tax reduction as well.

### Other provinces and territories

| # | Code | Form | Sales tax | Watch out for |
|---|---|---|---|---|
| 1 | `CA-MB` | MB428 | GST + RST | RST is not recoverable, like BC PST |
| 2 | `CA-SK` | SK428 | GST + PST | PST is not recoverable |
| 3 | `CA-NB` | NB428 | HST | Verify the HST rate for the year |
| 4 | `CA-NL` | NL428 | HST | Verify the HST rate for the year |
| 5 | `CA-PE` | PE428 | HST | Verify the HST rate for the year |
| 6 | `CA-YT`, `CA-NT`, `CA-NU` | YT428, NT428, NU428 | GST | Territorial credits and benefits |

For `GST+RST` (Manitoba), use `"type": "GST+PST"` with a note in `sources`, or propose a new type in your pull request.

## 7. Required unit tests

Put tests in `tests/test_<prov>.py` (matching `tests/test_ontario.py` and `tests/test_quebec.py`). A pull request needs all of these:

| # | Test | Why |
|---|---|---|
| 1 | Data file loads and passes the JSON Schema in section 3 | Catches typos and floats |
| 2 | Brackets ascend, only the last bound is `null`, rates are between 0 and 1 | Catches ordering mistakes |
| 3 | Every `sources` value contains an `https://` URL on an allowed domain (section 8) | Enforces primary sources |
| 4 | Zero and negative taxable income give zero tax | Edge cases |
| 5 | Income exactly **at** each bracket bound, and one cent above it | Off-by-one errors |
| 6 | A high income in the top bracket | Open-ended last bracket |
| 7 | Basic personal amount credit equals `bpa * credit_rate` | Credit wiring |
| 8 | At least one golden case per year, worked by hand from the official form, with the worksheet in a comment | Real-world check |
| 9 | An unsupported year raises `PluginError` via `check_year()` | No silent fallback |
| 10 | `sales_tax_info()` returns the right regime, rates, and return form | Sales tax wiring |
| 11 | Every `FormLineItem` from `form_lines()` matches `catalog.json` | Workbook consistency |
| 12 | `fisca jurisdictions --json` lists the new code and years | Registry wiring |
| 13 | All amounts are `Decimal` (no `float` anywhere in results) | Precision |

Example boundary test:

```python
from decimal import Decimal
from fisca_free.lawdata import parse_brackets
from fisca_free.money import D, bracket_tax

def test_bc_2025_first_bracket_boundary(bc_plugin):
    table = bc_plugin.year(2025)
    brackets = parse_brackets(table["brackets"])
    upper, rate = brackets[0]
    next_rate = brackets[1][1]
    assert upper is not None
    assert bracket_tax(upper, brackets) == upper * rate
    cent = D("0.01")
    assert bracket_tax(upper + cent, brackets) == upper * rate + cent * next_rate
```

## 8. Primary-source verification rules

1. **Allowed sources only:** `canada.ca`, `laws-lois.justice.gc.ca`, `revenuquebec.ca`, `quebec.ca`, and the official provincial or territorial government domain (for example `gov.bc.ca`, `alberta.ca`, `novascotia.ca`, `ontario.ca`, `gov.mb.ca`, `saskatchewan.ca`, `gnb.ca`, `gov.nl.ca`, `princeedwardisland.ca`, `yukon.ca`, `gov.nt.ca`, `gov.nu.ca`).
2. **Not allowed:** tax blogs, firm newsletters, online calculators, Wikipedia, forums, and AI model output. You may use them to find the official page, never as the source.
3. **One year, one form.** Take each year's values from that year's form or official rate page. Never compute indexation yourself.
4. **Record the source** in the `sources` object with a title and URL. If a value comes from a worksheet line, name the line.
5. **Two-person rule.** A reviewer other than the author re-checks every number against the source before merge.
6. **Mid-year changes** (like a rate change on a specific date) need effective-dated data. Do not average or prorate.
7. **Corrections:** if the government corrects a form, update the value, cite the corrected publication, and note it in the pull request.

## 9. Pull request checklist

Copy this into your pull request description:

```markdown
- [ ] Plugin implements `JurisdictionPlugin` (`sales_tax_info`, `compute_provincial_tax`, `form_codes`, `form_lines`, and optional hooks only where needed)
- [ ] `fisca_free/data/laws/ca_<prov>.json` added; all numbers are strings
- [ ] Every value has a primary-source URL in `sources` (allowed domains only)
- [ ] `catalog.json` entries appended; no other entries changed
- [ ] Registered via `_ensure_builtins()` in `fisca_free/jurisdictions/base.py` (or exports `PLUGIN` for `--plugins DIR`)
- [ ] All 13 required tests added and passing (`python3 -m pytest`)
- [ ] Golden case worked by hand from the official form for each year
- [ ] `fisca jurisdictions` and `fisca forms --jurisdiction CA-<PROV>` show the new data
- [ ] README.md, SKILL.md, and docs/LAWS_AND_FORMS.md tables updated
- [ ] Synthetic data only ("Alex Example"); no real taxpayer information
- [ ] A second person re-verified every number against the source
```
