import json
from decimal import Decimal

import pytest

from fisca_free.models import TaxProfile
from fisca_free.profile import ProfileError, load_profile, profile_from_dict, save_profile, validate_profile
from fisca_free.safepath import UnsafePathError


def base(**kw):
    d = {"schema_version": 1, "jurisdiction": "CA-QC", "tax_year": 2025}
    d.update(kw)
    return d


def test_round_trip(workspace):
    p = TaxProfile(jurisdiction="CA-ON", tax_year=2024, vehicle=True, harness="opencode",
                   instalments_paid=Decimal("500.00"))
    save_profile(workspace, p)
    loaded = load_profile(workspace)
    assert loaded.jurisdiction == "CA-ON" and loaded.vehicle and loaded.harness == "opencode"
    assert loaded.instalments_paid == Decimal("500.00")
    assert loaded.created_at


@pytest.mark.parametrize("bad", [
    {"schema_version": 2}, {"jurisdiction": "CA-ZZ"}, {"tax_year": 2017}, {"tax_year": "abc"},
    {"filing_type": "corporation"}, {"harness": "unknown"}, {"vehicle": "yes"},
    {"home_office_details": {"business_share": "2"}}, {"home_office_details": {"pool": "1"}},
    {"capital_assets": [{"cca_class": "50", "acquisition_date": "01/02/2025"}]},
    {"other_income": "lots"},
])
def test_invalid_profiles(bad):
    with pytest.raises(ProfileError):
        profile_from_dict(base(**bad))
    assert validate_profile(base(**bad))


def test_details_parsed():
    p = profile_from_dict(base(home_office_details={"business_share": "0.1", "heating": "1000"},
                               capital_assets=[{"description": "Laptop", "cca_class": "50", "cost": "2000",
                                                "acquisition_date": "2025-03-01", "aiip": True}]))
    assert p.home_office_input.heating == Decimal("1000")
    assert p.capital_assets[0].aiip is True


def test_load_rejects_traversal(workspace):
    with pytest.raises(UnsafePathError):
        load_profile(workspace, "../fisca-profile.json")


def test_load_invalid_json(workspace):
    (workspace / "fisca-profile.json").write_text("{")
    with pytest.raises(ProfileError):
        load_profile(workspace)


def test_saved_file_has_required_keys(workspace):
    path = save_profile(workspace, TaxProfile())
    data = json.loads(path.read_text())
    for key in ("schema_version", "jurisdiction", "tax_year", "filing_type", "gst_hst_qst_registered",
                "home_office", "vehicle", "cca_enabled", "multi_currency", "harness", "disclaimer_accepted",
                "created_at"):
        assert key in data
