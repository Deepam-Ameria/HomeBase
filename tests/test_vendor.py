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
    monkeypatch.setattr(vendor, "deep_reviews", lambda q, g, c, o, say: (c, o + ["from reviews"]))
    monkeypatch.setattr(vendor, "compare_prices", lambda q, g, c: None)
    monkeypatch.setattr(vendor, "recent_changes", lambda q, g: None)

    r = vendor.build_vendor_report("taco?", progress=msgs.append)

    VendorReport.model_validate(r.model_dump())
    assert [f.key for f in r.factors] == ["transit", "competition", "demand", "footfall", "parking", "risks"]
    kinds = [p.kind for p in r.places]
    assert kinds[:2] == ["site", "transit"] and kinds.count("competitor") == 1 and "parking" in kinds
    assert {s.url for s in r.sources} == {"https://yelp.com/a", "https://b.com"}  # deduped
    assert r.nearest_station.name == "West End" and msgs


def test_find_review_pages_skips_yelp_and_requires_name_match(monkeypatch):
    def fake_search(query, **kw):
        assert "yelp.com" in kw["exclude_domains"]
        return {"results": [{"url": "https://theinfatuation.com/el-tesoro", "title": "El Tesoro review", "content": ""},
                            {"url": "https://other.com/x", "title": "Unrelated taco list", "content": "nothing"}]}
    monkeypatch.setattr(vendor, "search", fake_search)
    comps = [Competitor(name="El Tesoro", source_url="https://www.yelp.com/biz/el-tesoro")]
    pages = vendor.find_review_pages(comps, "West End Atlanta")
    assert pages == {"El Tesoro": ["https://theinfatuation.com/el-tesoro"]}


def test_deep_reviews_falls_back_when_nothing_readable(monkeypatch):
    monkeypatch.setattr(vendor, "find_review_pages", lambda c, a: {"X": ["https://a.com"]})
    monkeypatch.setattr(vendor, "read_reviews", lambda pages: [])
    comps = [Competitor(name="X")]
    assert vendor.deep_reviews(Q, GEO, comps, ["o"]) == (comps, ["o"])


def test_deep_reviews_uses_enriched_output(monkeypatch):
    monkeypatch.setattr(vendor, "find_review_pages", lambda c, a: {"X": ["https://a.com"]})
    monkeypatch.setattr(vendor, "read_reviews", lambda pages: [{"url": "https://a.com", "raw_content": "great"}])
    enriched = vendor._Enriched(competitors=[Competitor(name="X", rating=4.5, review_quotes=["great"])],
                                opportunities=["faster service"])
    monkeypatch.setattr(vendor, "enrich_competitors", lambda q, c, o, p: enriched)
    comps, opps = vendor.deep_reviews(Q, GEO, [Competitor(name="X")], ["o"])
    assert comps[0].review_quotes == ["great"] and opps == ["faster service"]


def test_compare_prices_none_without_results(monkeypatch):
    monkeypatch.setattr(vendor, "find_menu_prices", lambda q, g, c: [])
    assert vendor.compare_prices(Q, GEO, [Competitor(name="X")]) is None


def test_compare_prices_never_raises(monkeypatch):
    monkeypatch.setattr(vendor, "find_menu_prices", lambda q, g, c: [{"competitor": "X", "url": "u", "content": "$4"}])
    def boom(*a, **k):
        raise RuntimeError("overloaded")
    monkeypatch.setattr(vendor, "_claude", boom)
    monkeypatch.setattr(vendor, "cached", lambda ns, payload, fn: fn())
    assert vendor.compare_prices(Q, GEO, [Competitor(name="X")]) is None


def test_optional_features_can_be_switched_off(monkeypatch):
    called = []
    monkeypatch.setattr(vendor, "parse_vendor_question", lambda q: Q)
    monkeypatch.setattr(vendor, "locate", lambda p: GEO)
    monkeypatch.setattr(vendor, "_stations", lambda: STATIONS)
    monkeypatch.setattr(vendor, "search_many", lambda qs, max_workers=9: [])
    monkeypatch.setattr(vendor, "analyze_market", lambda *a: vendor._Market(
        competitors=[], competition=_factor("competition"), demand=_factor("demand")))
    monkeypatch.setattr(vendor, "analyze_site", lambda *a: vendor._Site(
        transit=_factor("transit"), footfall=_factor("footfall"), parking=_factor("parking"), risks=_factor("risks")))
    monkeypatch.setattr(vendor, "write_verdict", lambda *a: Verdict(rating="mixed", headline="h", summary="s"))
    monkeypatch.setattr(vendor, "deep_reviews", lambda *a: called.append("deep") or (a[2], a[3]))
    monkeypatch.setattr(vendor, "compare_prices", lambda *a: called.append("prices"))
    monkeypatch.setattr(vendor, "recent_changes", lambda *a: called.append("monitor"))
    r = vendor.build_vendor_report("x", deep=False, prices=False, monitor=False)
    assert called == [] and r.price_comparison is None and r.recent_changes is None
    vendor.build_vendor_report("x")
    assert sorted(called) == ["deep", "monitor", "prices"]
