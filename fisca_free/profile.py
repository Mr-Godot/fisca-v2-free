"""Load, save and validate ``fisca-profile.json`` (schema version 1)."""

from __future__ import annotations

import datetime as dt
import json
import os
from decimal import Decimal
from pathlib import Path
from typing import Any

from fisca_free.models import (
    FILING_TYPES,
    HARNESSES,
    CapitalAsset,
    HomeOfficeInput,
    TaxProfile,
    to_jsonable,
)
from fisca_free.money import ZERO, D, MoneyError
from fisca_free.privacy import mask_sensitive_text
from fisca_free.safepath import safe_resolve_within

PROFILE_FILENAME = "fisca-profile.json"
SCHEMA_VERSION = 1
BOOL_FIELDS = ("gst_hst_qst_registered", "home_office", "vehicle", "cca_enabled", "multi_currency",
               "disclaimer_accepted")


class ProfileError(ValueError):
    """Raised for invalid profile content."""


def _bool(data: dict[str, Any], key: str) -> bool:
    value = data.get(key, False)
    if not isinstance(value, bool):
        raise ProfileError(f"{key} must be true or false")
    return value


def _decimal(value: Any, name: str) -> Decimal:
    if value is None or value == "":
        return ZERO
    try:
        result = D(value)
    except MoneyError as exc:
        raise ProfileError(f"{name}: {exc}") from exc
    return result


def _home_office(raw: Any) -> HomeOfficeInput | None:
    if raw in (None, {}):
        return None
    if not isinstance(raw, dict):
        raise ProfileError("home_office_details must be an object")
    hoi = HomeOfficeInput()
    allowed = {"business_share", *HomeOfficeInput.UTILITY_FIELDS, *HomeOfficeInput.OTHER_FIELDS}
    for key, value in raw.items():
        if key not in allowed:
            raise ProfileError(f"home_office_details: unknown field {key!r}")
        amount = _decimal(value, f"home_office_details.{key}")
        if amount < ZERO:
            raise ProfileError(f"home_office_details.{key} cannot be negative")
        setattr(hoi, key, amount)
    if hoi.business_share > Decimal("1"):
        raise ProfileError("home_office_details.business_share must be between 0 and 1")
    return hoi


def _assets(raw: Any) -> list[CapitalAsset]:
    if raw in (None, []):
        return []
    if not isinstance(raw, list):
        raise ProfileError("capital_assets must be a list")
    assets = []
    for i, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            raise ProfileError(f"capital_assets[{i}] must be an object")
        acq = item.get("acquisition_date")
        try:
            acq_date = dt.date.fromisoformat(acq) if acq else None
        except ValueError as exc:
            raise ProfileError(f"capital_assets[{i}].acquisition_date must be YYYY-MM-DD") from exc
        share = _decimal(item.get("business_share", "1"), f"capital_assets[{i}].business_share")
        if share < ZERO or share > Decimal("1"):
            raise ProfileError(f"capital_assets[{i}].business_share must be between 0 and 1")
        assets.append(CapitalAsset(
            description=mask_sensitive_text(str(item.get("description", f"asset {i}")))[:120],
            cca_class=str(item.get("cca_class", "")),
            cost=_decimal(item.get("cost"), "cost"),
            opening_ucc=_decimal(item.get("opening_ucc"), "opening_ucc"),
            disposal_proceeds=_decimal(item.get("disposal_proceeds"), "disposal_proceeds"),
            business_share=share,
            acquisition_date=acq_date,
            aiip=bool(item.get("aiip", False)),
        ))
    return assets


def profile_from_dict(data: dict[str, Any]) -> TaxProfile:
    if not isinstance(data, dict):
        raise ProfileError("profile must be a JSON object")
    version = data.get("schema_version", SCHEMA_VERSION)
    if isinstance(version, bool) or version != SCHEMA_VERSION:
        raise ProfileError(f"unsupported schema_version {version!r}; expected {SCHEMA_VERSION}")
    from fisca_free.jurisdictions import base as registry

    jurisdiction = str(data.get("jurisdiction", "")).strip().upper()
    try:
        plugin = registry.get(jurisdiction)
    except registry.PluginError as exc:
        codes = ", ".join(p.code for p in registry.list_all())
        raise ProfileError(f"jurisdiction must be one of {codes}") from exc
    raw_year = data.get("tax_year", 0)
    try:
        if isinstance(raw_year, bool):
            raise TypeError
        year = int(raw_year)
        if year != raw_year and str(year) != str(raw_year).strip():
            raise ValueError
    except (TypeError, ValueError, OverflowError) as exc:
        raise ProfileError("tax_year must be an integer") from exc
    try:
        plugin.check_year(year)
    except registry.PluginError as exc:
        raise ProfileError(str(exc)) from exc
    filing = data.get("filing_type", "sole_proprietor")
    if filing not in FILING_TYPES:
        raise ProfileError(f"filing_type must be one of {', '.join(FILING_TYPES)}")
    harness = data.get("harness", "standalone-cli")
    if harness not in HARNESSES:
        raise ProfileError(f"harness must be one of {', '.join(HARNESSES)}")
    profile = TaxProfile(
        jurisdiction=jurisdiction,
        tax_year=year,
        filing_type=filing,
        harness=harness,
        created_at=str(data.get("created_at", "")),
        schema_version=SCHEMA_VERSION,
        other_income=_decimal(data.get("other_income"), "other_income"),
        instalments_paid=_decimal(data.get("instalments_paid"), "instalments_paid"),
        home_office_input=_home_office(data.get("home_office_details")),
        capital_assets=_assets(data.get("capital_assets")),
    )
    for key in BOOL_FIELDS:
        setattr(profile, key, _bool(data, key))
    return profile


def profile_to_dict(profile: TaxProfile) -> dict[str, Any]:
    out: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "jurisdiction": profile.jurisdiction,
        "tax_year": profile.tax_year,
        "filing_type": profile.filing_type,
        "gst_hst_qst_registered": profile.gst_hst_qst_registered,
        "home_office": profile.home_office,
        "vehicle": profile.vehicle,
        "cca_enabled": profile.cca_enabled,
        "multi_currency": profile.multi_currency,
        "harness": profile.harness,
        "disclaimer_accepted": profile.disclaimer_accepted,
        "created_at": profile.created_at,
    }
    if profile.other_income:
        out["other_income"] = to_jsonable(profile.other_income)
    if profile.instalments_paid:
        out["instalments_paid"] = to_jsonable(profile.instalments_paid)
    if profile.home_office_input is not None:
        out["home_office_details"] = to_jsonable(profile.home_office_input)
    if profile.capital_assets:
        out["capital_assets"] = to_jsonable(profile.capital_assets)
    return out


def validate_profile(data: dict[str, Any]) -> list[str]:
    """Return a list of validation errors (empty when valid)."""
    try:
        profile_from_dict(data)
    except ProfileError as exc:
        return [str(exc)]
    return []


def load_profile(root: str | os.PathLike[str], relpath: str | os.PathLike[str] = PROFILE_FILENAME) -> TaxProfile:
    path = safe_resolve_within(root, relpath)
    if not path.is_file():
        raise ProfileError("profile file not found; run 'fisca init' first")
    try:
        data = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
    except json.JSONDecodeError as exc:
        raise ProfileError(f"profile is not valid JSON (line {exc.lineno})") from exc
    except RecursionError as exc:
        raise ProfileError("profile JSON is nested too deeply") from exc
    return profile_from_dict(data)


def save_profile(root: str | os.PathLike[str], profile: TaxProfile,
                 relpath: str | os.PathLike[str] = PROFILE_FILENAME) -> Path:
    if not profile.created_at:
        profile.created_at = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    path = safe_resolve_within(root, relpath)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(profile_to_dict(profile), indent=2) + "\n", encoding="utf-8")
    return path
