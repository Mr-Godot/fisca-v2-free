import datetime as dt
from decimal import Decimal

import pytest

from fisca_free.engine.cca import compute_asset, compute_schedule, total_claimed
from fisca_free.models import CapitalAsset


def asset(cls, cost="0", **kw):
    return CapitalAsset(description="Example asset", cca_class=cls, cost=Decimal(cost), **kw)


def test_class_50_half_year_rule():
    r = compute_asset(2025, asset("50", "2000"))
    assert r["rule"] == "half_year"
    assert r["cca"] == Decimal("550.00")
    assert r["closing_ucc"] == Decimal("1450.00")


def test_class_50_aiip_2023_is_1_5x():
    r = compute_asset(2023, asset("50", "2000", aiip=True))
    assert r["cca"] == Decimal("1650.00")
    assert r["closing_ucc"] == Decimal("350.00")


def test_aiip_2024_suspends_half_year_without_enhancement():
    r = compute_asset(2025, asset("50", "2000", aiip=True))
    assert r["cca"] == Decimal("1100.00")


def test_aiip_ends_after_2027():
    from fisca_free.engine.cca import aiip_factor, cca_classes

    assert aiip_factor(2028, cca_classes()["50"], asset("50", "1", aiip=True)) is None


def test_aiip_2018_requires_post_nov_20_acquisition():
    late = compute_asset(2018, asset("8", "1000", aiip=True, acquisition_date=dt.date(2018, 12, 1)))
    early = compute_asset(2018, asset("8", "1000", aiip=True, acquisition_date=dt.date(2018, 6, 1)))
    assert late["cca"] == Decimal("300.00")
    assert early["cca"] == Decimal("100.00")


def test_class_12_no_half_year():
    r = compute_asset(2025, asset("12", "400"))
    assert r["rule"] == "none"
    assert r["cca"] == Decimal("400.00")
    assert r["closing_ucc"] == Decimal("0.00")


def test_opening_ucc_only():
    r = compute_asset(2025, asset("8", opening_ucc=Decimal("10000")))
    assert r["cca"] == Decimal("2000.00")
    assert r["closing_ucc"] == Decimal("8000.00")


def test_business_use_share():
    r = compute_asset(2025, asset("10", "20000", business_share=Decimal("0.6")))
    assert r["cca"] == Decimal("3000.00")
    assert r["cca_claimed"] == Decimal("1800.00")
    assert r["closing_ucc"] == Decimal("17000.00")


def test_dispositions_reduce_net_additions():
    r = compute_asset(2025, asset("8", "1000", opening_ucc=Decimal("5000"), disposal_proceeds=Decimal("400")))
    # UCC 5600, half-year on net additions 600 -> base 5300 x 20%
    assert r["cca"] == Decimal("1060.00")


def test_recapture():
    flags = []
    r = compute_asset(2025, asset("8", opening_ucc=Decimal("1000"), disposal_proceeds=Decimal("1500")), flags)
    assert r["recapture"] == Decimal("500.00")
    assert r["cca"] == Decimal("0")
    assert any(f.code == "cca_recapture" for f in flags)


def test_invalid_class_flagged():
    flags = []
    rows = compute_schedule(2025, [asset("99", "100")], flags)
    assert rows == []
    assert flags[0].code == "cca_invalid"


def test_class_10_1_flag():
    flags = []
    compute_asset(2025, asset("10.1", "40000"), flags)
    assert any(f.code == "cca_class_10_1_ceiling" for f in flags)


def test_invalid_share():
    with pytest.raises(ValueError):
        compute_asset(2025, asset("8", "100", business_share=Decimal("1.5")))


def test_total_claimed():
    rows = compute_schedule(2025, [asset("12", "400"), asset("50", "2000")])
    assert total_claimed(rows) == Decimal("950.00")


def test_class_12_software_flagged_for_half_year_rule():
    flags = []
    compute_asset(2025, asset("12", "400"), flags)
    hit = [f for f in flags if f.code == "cca_class_12_software"]
    assert hit and hit[0].severity == "warning" and "half-year" in hit[0].message


def test_class_10_1_no_recapture_on_disposal():
    flags = []
    r = compute_asset(2025, asset("10.1", "0", opening_ucc=Decimal("20000"), disposal_proceeds=Decimal("25000")),
                      flags)
    assert r["recapture"] == Decimal("0") and r["rule"] == "no_recapture_10_1"
    assert not any(f.code == "cca_recapture" for f in flags)
    info = [f for f in flags if f.code == "cca_class_10_1_disposition"]
    assert info and info[0].severity == "info"


def test_other_classes_still_recapture():
    flags = []
    r = compute_asset(2025, asset("8", "0", opening_ucc=Decimal("1000"), disposal_proceeds=Decimal("1500")), flags)
    assert r["recapture"] == Decimal("500.00")
