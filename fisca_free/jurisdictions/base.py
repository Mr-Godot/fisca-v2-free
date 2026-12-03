"""Jurisdiction plugin contract and registry."""

from __future__ import annotations

import importlib.util
import os
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

from fisca_free.models import FormLineItem, JurisdictionSummary, ReviewFlag
from fisca_free.money import ZERO
from fisca_free.safepath import UnsafePathError, safe_resolve_within

_CODE_RE = re.compile(r"^CA-[A-Z]{2,3}$")
_PLUGIN_FILE_RE = re.compile(r"^[a-z][a-z0-9_]{0,40}\.py$")


class PluginError(ValueError):
    """Raised for invalid or conflicting jurisdiction plugins."""


@dataclass
class BusinessFigures:
    """Inputs a provincial plugin may adjust (all full-year CAD amounts)."""

    gross_sales: Decimal = ZERO
    meals_total: Decimal = ZERO
    meals_federal_deduction: Decimal = ZERO
    home_office: Any = None  # HomeOfficeInput or None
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

    code: str = ""
    name: str = ""
    supported_years: tuple[int, ...] = ()
    is_federal: bool = False
    replaces_cpp: bool = False  # True when the province runs its own pension plan (Quebec QPP)
    federal_abatement_rate: Decimal = ZERO

    @abstractmethod
    def sales_tax_info(self) -> dict[str, Any]:
        """Return the sales tax regime: type, rates and return form."""

    @abstractmethod
    def compute_provincial_tax(self, ctx: ProvincialContext) -> JurisdictionSummary:
        """Compute provincial income tax and provincial-only contributions."""

    def compute_payroll_contributions(self, tax_year: int, self_employment_income: Decimal) -> dict[str, Decimal]:
        """Self-employed pension and parental insurance contributions.

        Provinces without their own plan return an empty dict and the
        federal CPP engine applies.
        """
        return {}

    def business_expense_adjustments(self, tax_year: int, figures: BusinessFigures) -> dict[str, Decimal]:
        """Return provincial adjustments to business income.

        Keys are free-form labels; positive values *increase* provincial net
        business income relative to the federal T2125 figure.
        """
        return {}

    @abstractmethod
    def form_codes(self) -> list[str]:
        """Official form codes used by this jurisdiction."""

    def form_lines(self, summary: JurisdictionSummary) -> list[FormLineItem]:
        return []

    def sources(self) -> dict[str, str]:
        return {}

    def check_year(self, tax_year: int) -> None:
        if int(tax_year) not in self.supported_years:
            years = ", ".join(str(y) for y in self.supported_years)
            raise PluginError(f"{self.code} does not support tax year {tax_year} (supported: {years})")

    def describe(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "name": self.name,
            "supported_years": list(self.supported_years),
            "sales_tax": self.sales_tax_info(),
            "forms": self.form_codes(),
        }


_REGISTRY: dict[str, JurisdictionPlugin] = {}


def register(plugin: JurisdictionPlugin | type[JurisdictionPlugin], replace: bool = False) -> JurisdictionPlugin:
    """Register a plugin instance (or class, which is instantiated).

    Built-in codes (``BUILTIN_CODES``) can never be registered or replaced
    through this function, even with ``replace=True``.
    """
    instance = _validate(plugin)
    if instance.code in BUILTIN_CODES:
        raise PluginError(f"cannot register or replace built-in jurisdiction {instance.code}")
    return _store(instance, replace)


def _validate(plugin: JurisdictionPlugin | type[JurisdictionPlugin]) -> JurisdictionPlugin:
    instance = plugin() if isinstance(plugin, type) else plugin
    if not isinstance(instance, JurisdictionPlugin):
        raise PluginError("plugin must subclass JurisdictionPlugin")
    code = instance.code
    if not _CODE_RE.match(code or ""):
        raise PluginError(f"invalid jurisdiction code {code!r}; expected e.g. 'CA-BC'")
    if not instance.supported_years or not all(isinstance(y, int) for y in instance.supported_years):
        raise PluginError(f"{code}: supported_years must be a non-empty tuple of ints")
    return instance


def _store(instance: JurisdictionPlugin, replace: bool) -> JurisdictionPlugin:
    if instance.code in _REGISTRY and not replace:
        raise PluginError(f"jurisdiction {instance.code} is already registered")
    _REGISTRY[instance.code] = instance
    return instance


def unregister(code: str) -> None:
    if code in BUILTIN_CODES:
        raise PluginError(f"cannot unregister built-in jurisdiction {code}")
    _REGISTRY.pop(code, None)


def get(code: str) -> JurisdictionPlugin:
    _ensure_builtins()
    key = (code or "").strip().upper()
    if key not in _REGISTRY:
        raise PluginError(f"unknown jurisdiction {code!r}; installed: {', '.join(sorted(_REGISTRY))}")
    return _REGISTRY[key]


def list_all() -> list[JurisdictionPlugin]:
    _ensure_builtins()
    return [_REGISTRY[k] for k in sorted(_REGISTRY)]


def load_external_plugins(plugin_dir: str | os.PathLike[str]) -> list[str]:
    """Load ``*.py`` plugin files from a user directory.

    Safety rules: only plain lowercase file names, no symlinks escaping the
    directory, files under 256 KB, and each module must expose a
    ``PLUGIN`` attribute that is a ``JurisdictionPlugin`` subclass or
    instance. Built-in jurisdictions cannot be replaced. Plugins are local
    Python code that runs with your permissions: this is not a sandbox, so
    only load directories you trust.
    """
    _ensure_builtins()
    root = Path(plugin_dir).expanduser()
    if not root.is_dir():
        raise PluginError("plugin directory not found")
    loaded: list[str] = []
    for entry in sorted(root.iterdir()):
        if not _PLUGIN_FILE_RE.match(entry.name):
            continue
        try:
            path = safe_resolve_within(root, entry.name)
        except UnsafePathError:
            continue
        if not path.is_file() or path.stat().st_size > 256 * 1024:
            continue
        spec = importlib.util.spec_from_file_location(f"fisca_user_plugin_{path.stem}", path)
        if spec is None or spec.loader is None:
            continue
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        candidate = getattr(module, "PLUGIN", None)
        if candidate is None:
            raise PluginError(f"{entry.name}: missing PLUGIN attribute")
        instance = candidate() if isinstance(candidate, type) else candidate
        if not isinstance(instance, JurisdictionPlugin):
            raise PluginError(f"{entry.name}: PLUGIN is not a JurisdictionPlugin")
        if instance.code in BUILTIN_CODES:
            raise PluginError(f"{entry.name}: cannot override built-in jurisdiction {instance.code}")
        register(instance, replace=True)
        loaded.append(instance.code)
    return loaded


BUILTIN_CODES = ("CA-FED", "CA-QC", "CA-ON")
_BUILTINS_LOADED = False


def _ensure_builtins() -> None:
    global _BUILTINS_LOADED
    if _BUILTINS_LOADED:
        return
    _BUILTINS_LOADED = True
    from fisca_free.jurisdictions.ca_federal import FederalPlugin
    from fisca_free.jurisdictions.ca_on import OntarioPlugin
    from fisca_free.jurisdictions.ca_qc import QuebecPlugin

    for cls in (FederalPlugin, QuebecPlugin, OntarioPlugin):
        if cls.code not in _REGISTRY:
            _store(_validate(cls), replace=False)
