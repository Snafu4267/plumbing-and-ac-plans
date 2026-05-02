from owner_operator_leads.regions import MONTGOMERY_COUNTY_TEXAS, ll_param


def test_ll_param_format():
    assert ll_param(30.0, -95.5, zoom=14) == "@30.0,-95.5,14z"


def test_pilot_towns_registered():
    for name in ("conroe", "magnolia", "montgomery"):
        assert name in MONTGOMERY_COUNTY_TEXAS
        lat, lon = MONTGOMERY_COUNTY_TEXAS[name]
        assert -96 < lon < -95
        assert 30 < lat < 31
