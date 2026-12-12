from homebase.models.briefing import Geo
from homebase.models.vendor import VendorQuery
from homebase.vendor_watch import change_kind, is_relevant, watch_concept

GEO = Geo(lat=33.73, lon=-84.41, neighborhood="West End", npu="T")
Q = VendorQuery(question="x", business_type="taco restaurant", concept="tacos", place="West End")


def _r(url, title, content="", date="Wed, 25 Nov 2026 10:00:00 GMT"):
    return {"url": url, "title": title, "content": content, "published_date": date, "score": 0.5}


def make_searcher(results, fail_first=False):
    calls = []

    def searcher(query, **kwargs):
        calls.append((query, kwargs))
        if fail_first and len(calls) == 1:
            raise RuntimeError("tavily down")
        return {"results": list(results)}
    searcher.calls = calls
    return searcher


RESULTS = [
    _r("https://a.com/1", "Taco spot opening on Ralph David Abernathy in West End"),
    _r("https://b.com/2", "Beloved West End restaurant closing after 20 years"),
    _r("https://c.com/3", "New taco shop opens in Midtown", "Midtown gets tacos"),        # other neighborhood
    _r("https://d.com/4", "West End council approves data center rezoning"),           # off-concept
    _r("https://e.com/5", "West End taco truck guide", date=None),                     # undated
]


def test_relevance_filter():
    assert is_relevant(RESULTS[0], Q, GEO)
    assert is_relevant(RESULTS[1], Q, GEO)          # food word counts for a food business
    assert not is_relevant(RESULTS[2], Q, GEO)
    assert not is_relevant(RESULTS[3], Q, GEO)
    barber = VendorQuery(question="x", business_type="barbershop", concept="barber", place="West End")
    assert not is_relevant(RESULTS[1], barber, GEO)  # restaurant news isn't relevant to a barber


def test_change_kind():
    assert change_kind("Taco spot opening soon") == "opening"
    assert change_kind("Diner closed for good") == "closing"
    assert change_kind("Restaurant shutters after 5 years") == "closing"
    assert change_kind("Best tacos in town") == "other"
    assert change_kind("Mayor discloses budget") == "other"


def test_first_check_tags_and_filters_then_second_is_quiet(tmp_path):
    s = make_searcher(RESULTS)
    w = watch_concept(Q, GEO, searcher=s, watch_dir=tmp_path)
    summaries = [c.summary for c in w.changes]
    assert summaries == ["🟢 Opening: Taco spot opening on Ralph David Abernathy in West End",
                         "🔴 Closing: Beloved West End restaurant closing after 20 years"]
    assert len(s.calls) == 4
    assert all(k["time_range"] == "month" and k["include_published_date"] for _, k in s.calls)
    assert (tmp_path / "tacos-west-end.json").exists()

    w2 = watch_concept(Q, GEO, searcher=make_searcher(RESULTS), watch_dir=tmp_path)
    assert w2.changes == []


def test_failing_search_is_tolerated(tmp_path):
    w = watch_concept(Q, GEO, searcher=make_searcher(RESULTS[:1], fail_first=True), watch_dir=tmp_path)
    assert len(w.changes) == 1

    def boom(query, **kwargs):
        raise RuntimeError("down")
    assert watch_concept(Q, GEO, searcher=boom, watch_dir=tmp_path / "x").changes == []
