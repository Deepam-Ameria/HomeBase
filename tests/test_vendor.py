import homebase.vendor as vendor
from homebase.models.briefing import Geo, Source
from homebase.models.vendor import Competitor, Factor, Verdict, VendorQuery, VendorReport

GEO = Geo(lat=33.7373, lon=-84.4140, neighborhood="West End", npu="T", matched_address="680 LEE ST SW")
STATIONS = [{"name": "West End", "lat": 33.73612, "lon": -84.41364},
            {"name": "Five Points", "lat": 33.75387, "lon": -84.39157}]
Q = VendorQuery(question="taco place near 680 Lee St SW?", business_type="taco restaurant", concept="tacos",
                place="680 Lee St SW")


def _factor(key, url=None):
    return Factor(key=key, label=key.title(), signal="ok", finding=f"{key} finding",
                  sources=[Source(title=key, url=url)] if url else [])


def test_haversine_known_distance():
    # West End -> Five Points is about 1.8 miles straight-line
    d = vendor.haversine_mi(33.73612, -84.41364, 33.75387, -84.39157)
    assert 1.6 < d < 2.0


def test_nearest_station_picks_closest_and_estimates_walk():
    st = vendor.nearest_station(GEO, STATIONS)
    assert st.name == "West End" and st.distance_mi < 0.2 and st.walk_min >= 1


def test_nearest_station_none_without_location_or_data():
    assert vendor.nearest_station(Geo(), STATIONS) is None
    assert vendor.nearest_station(GEO, []) is None


def test_queries_cover_all_factors_and_name_the_area():
    qs = vendor.plan_vendor_queries(Q, GEO)
    assert {q["label"] for q in qs} == {"competitors", "demand", "footfall", "parking", "transit", "risks"}
    assert all("West End" in q["query"] for q in qs)
    assert any("tacos" in q["query"] for q in qs if q["label"] == "competitors")


def test_build_vendor_report_end_to_end(monkeypatch):
    msgs = []
    monkeypatch.setattr(vendor, "parse_vendor_question", lambda q: Q)
    monkeypatch.setattr(vendor, "locate", lambda p: GEO)
    monkeypatch.setattr(vendor, "_stations", lambda: STATIONS)
    monkeypatch.setattr(vendor, "search_many", lambda qs, max_workers=9: [{"label": "competitors", "url": "u"}])
    market = vendor._Market(
        competitors=[Competitor(name="El Tesoro", address="1 Lee St SW", rating=3.6, source_url="https://yelp.com/a"),
                     Competitor(name="No Address Tacos")],
        competition=_factor("competition", "https://yelp.com/a"), demand=_factor("demand", "https://b.com"),
        opportunities=["better tacos"])
    site = vendor._Site(transit=_factor("transit"), footfall=_factor("footfall", "https://b.com"),
                        parking=_factor("parking"), risks=_factor("risks"),
                        pins=[vendor._SitePin(name="Deck", kind="parking", address="2 Lee St SW")])
    monkeypatch.setattr(vendor, "analyze_market", lambda *a: market)
    monkeypatch.setattr(vendor, "analyze_site", lambda *a: site)
    monkeypatch.setattr(vendor, "write_verdict", lambda *a: Verdict(rating="promising", headline="h", summary="s"))
    monkeypatch.setattr(vendor, "census_geocode", lambda a: {"lat": 33.74, "lon": -84.41, "matched": a})

    r = vendor.build_vendor_report("taco?", progress=msgs.append)

    VendorReport.model_validate(r.model_dump())
    assert [f.key for f in r.factors] == ["transit", "competition", "demand", "footfall", "parking", "risks"]
    kinds = [p.kind for p in r.places]
    assert kinds[:2] == ["site", "transit"] and kinds.count("competitor") == 1 and "parking" in kinds
    assert {s.url for s in r.sources} == {"https://yelp.com/a", "https://b.com"}  # deduped
    assert r.nearest_station.name == "West End" and msgs
