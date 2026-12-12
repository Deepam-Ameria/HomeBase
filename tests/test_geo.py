import pytest

from homebase.geo import locate as loc
from homebase.geo.locate import COUNCIL_FILE, NEIGHBORHOODS_FILE, find_polygon, neighborhood_centroid


def _boom(*a, **k):
    raise AssertionError("network geocoder should not be called")


def test_find_polygon_west_end():
    props = find_polygon(33.7373, -84.4140, NEIGHBORHOODS_FILE)
    assert props["NAME"] == "West End"
    assert props["NPU"] == "T"
    assert loc._district_label(find_polygon(33.7373, -84.4140, COUNCIL_FILE)) == "4"


def test_find_polygon_outside_returns_none():
    assert find_polygon(0.0, 0.0, NEIGHBORHOODS_FILE) is None


def test_neighborhood_centroid_case_insensitive():
    hit = neighborhood_centroid("  west END ")
    assert hit is not None
    lat, lon, props = hit
    assert props["NAME"] == "West End"
    assert find_polygon(lat, lon, NEIGHBORHOODS_FILE)["NAME"] == "West End"


def test_locate_neighborhood_name_offline(monkeypatch):
    monkeypatch.setattr(loc, "census_geocode", _boom)
    monkeypatch.setattr(loc, "nominatim_geocode", _boom)
    geo = loc.locate("Old Fourth Ward")
    assert geo.neighborhood == "Old Fourth Ward"
    assert geo.npu == "M"
    assert geo.lat is not None and geo.council_district


def test_locate_address_uses_census(monkeypatch):
    calls = []

    def fake_census(addr):
        calls.append(addr)
        return {"lat": 33.7373, "lon": -84.4140, "matched": "123 FAKE ST SW, ATLANTA, GA"}

    monkeypatch.setattr(loc, "census_geocode", fake_census)
    monkeypatch.setattr(loc, "nominatim_geocode", _boom)
    geo = loc.locate("123 Fake St SW")
    assert calls == ["123 Fake St SW, Atlanta, GA"]
    assert geo.matched_address == "123 FAKE ST SW, ATLANTA, GA"
    assert (geo.neighborhood, geo.npu, geo.council_district) == ("West End", "T", "4")


def test_locate_not_found(monkeypatch):
    monkeypatch.setattr(loc, "census_geocode", lambda q: None)
    monkeypatch.setattr(loc, "nominatim_geocode", lambda q: None)
    geo = loc.locate("Nowhere Special")
    assert geo.lat is None and geo.lon is None
    assert geo.neighborhood is None and geo.npu is None and geo.council_district is None
