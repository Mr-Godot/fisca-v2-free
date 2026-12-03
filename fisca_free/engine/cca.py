"""Capital cost allowance (CCA) schedule engine.

Rates, half-year rule flags and Accelerated Investment Incentive (AIIP)
multipliers come from ``fisca_free/data/laws/cca_classes.json``.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from fisca_free.lawdata import load_law
from fisca_free.models import CapitalAsset, ReviewFlag
from fisca_free.money import ZERO, D, clamp, money

HALF = Decimal("0.5")
# AIIP applies to property acquired after 2018-11-20 and available for use
# before 2028. For 2024 to 2027 the half-year rule is suspended but there is
# no further first-year enhancement.
AIIP_START = dt.date(2018, 11, 20)
AIIP_FULL_LAST_YEAR = 2023
AIIP_LAST_YEAR = 2027


def cca_classes() -> dict[str, dict[str, Any]]:
    return load_law("cca_classes")["classes"]


def cca_source() -> str:
    return str(load_law("cca_classes")["source"])


def aiip_factor(tax_year: int, class_info: dict[str, Any], asset: CapitalAsset) -> Decimal | None:
    """Return the AIIP first-year factor, or None when AIIP does not apply."""
    if not asset.aiip or tax_year > AIIP_LAST_YEAR:
        return None
    if tax_year == 2018 and (asset.acquisition_date is None or asset.acquisition_date <= AIIP_START):
        return None
    multiplier = D(class_info["aiip_multiplier"])
    if tax_year > AIIP_FULL_LAST_YEAR:
        return min(multiplier, Decimal("1"))
    return multiplier


def compute_asset(tax_year: int, asset: CapitalAsset, flags: list[ReviewFlag] | None = None) -> dict[str, Any]:
    flags = flags if flags is not None else []
    classes = cca_classes()
    key = str(asset.cca_class).strip()
    if key not in classes:
        raise ValueError(f"unsupported CCA class {key!r}; supported: {', '.join(classes)}")
    info = classes[key]
    rate_ = D(info["rate"])
    share = D(asset.business_share)
    if share < ZERO or share > Decimal("1"):
        raise ValueError("business_share must be between 0 and 1")
    opening = money(asset.opening_ucc)
    additions = money(asset.cost)
    dispositions = money(asset.disposal_proceeds)
    ucc_before = opening + additions - dispositions
    net_additions = clamp(additions - dispositions)
    recapture = ZERO
    adjustment = ZERO
    rule = "none"
    if ucc_before < ZERO and key == "10.1":
        # ITA s. 13(2): no recapture (and no terminal loss) for class 10.1.
        cca = ZERO
        closing = ZERO
        rule = "no_recapture_10_1"
    elif ucc_before < ZERO:
        recapture = -ucc_before
        cca = ZERO
        closing = ZERO
        rule = "recapture"
        flags.append(ReviewFlag("warning", "cca_recapture",
                                f"class {key}: dispositions exceed UCC; {recapture} recaptured into income"))
    else:
        factor = aiip_factor(tax_year, info, asset)
        if factor is not None:
            adjustment = money((factor - 1) * net_additions)
            rule = f"aiip_x{factor.normalize()}"
        elif info["half_year_rule"]:
            adjustment = -money(net_additions * HALF)
            rule = "half_year"
        base = clamp(ucc_before + adjustment)
        cca = min(money(base * rate_), ucc_before)
        closing = ucc_before - cca
    if key == "10.1" and additions > ZERO:
        flags.append(ReviewFlag("warning", "cca_class_10_1_ceiling",
                                "class 10.1 cost must be limited to the prescribed passenger vehicle ceiling "
                                "($37,000 before tax for 2024/2025); confirm the capital cost entered"))
    if key == "10.1" and dispositions > ZERO:
        flags.append(ReviewFlag("info", "cca_class_10_1_disposition",
                                "class 10.1 has no recapture or terminal loss, and fisca does not claim any. "
                                "In the year you sell a class 10.1 vehicle you owned at the start of the year, "
                                "half of the regular CCA may still be claimed; review this class by hand"))
    if key == "12" and additions > ZERO:
        flags.append(ReviewFlag("warning", "cca_class_12_software",
                                "class 12 application computer software is subject to the half-year rule "
                                "(50% of the cost in the first year) unless AIIP applies; fisca claims 100% for "
                                "class 12. Confirm the asset is a small tool or utensil, or reduce the claim"))
    if key == "54" and additions > ZERO:
        flags.append(ReviewFlag("info", "cca_class_54_enhanced",
                                "class 54 enhanced first-year allowance is not modeled; regular 30% rate used"))
    if tax_year == 2018 and asset.aiip and asset.acquisition_date is None:
        flags.append(ReviewFlag("warning", "cca_aiip_date",
                                "AIIP in 2018 needs an acquisition date after 2018-11-20; half-year rule applied"))
    return {
        "description": asset.description,
        "class": key,
        "rate": rate_,
        "opening_ucc": opening,
        "additions": additions,
        "dispositions": dispositions,
        "ucc_before_adjustment": ucc_before,
        "first_year_adjustment": adjustment,
        "rule": rule,
        "cca": cca,
        "business_share": share,
        "cca_claimed": money(cca * share),
        "closing_ucc": closing,
        "recapture": money(recapture * share),
    }


def compute_schedule(tax_year: int, assets: list[CapitalAsset],
                     flags: list[ReviewFlag] | None = None) -> list[dict[str, Any]]:
    flags = flags if flags is not None else []
    rows = []
    for asset in assets:
        try:
            rows.append(compute_asset(tax_year, asset, flags))
        except ValueError as exc:
            flags.append(ReviewFlag("error", "cca_invalid", f"{asset.description[:40]}: {exc}"))
    return rows


def total_claimed(rows: list[dict[str, Any]]) -> Decimal:
    return sum((r["cca_claimed"] for r in rows), ZERO)


def total_recapture(rows: list[dict[str, Any]]) -> Decimal:
    return sum((r["recapture"] for r in rows), ZERO)
