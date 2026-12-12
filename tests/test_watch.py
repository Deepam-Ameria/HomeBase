from homebase.models.briefing import Geo
from homebase.watch import _date, check_area, group_stories

GEO = Geo(lat=33.73, lon=-84.41, neighborhood="West End", npu="T")


def _r(url, title, date="Wed, 25 Nov 2026 10:00:00 GMT", content="news about West End"):
    return {"url": url, "title": title, "published_date": date, "content": content, "score": 0.5}


def make_searcher(results):
    calls = []

    def searcher(query, **kwargs):
        calls.append((query, kwargs))
        return {"results": list(results)}
    searcher.calls = calls
    return searcher


def test_date_parsing():
    assert _date({"published_date": "Wed, 25 Nov 2026 10:00:00 GMT"}) == "2026-11-25"
    assert _date({"published_date": "2026-11-25T10:00:00"}) == "2026-11-25"
    assert _date({"published_date": None}) is None
    assert _date({}) is None


def test_group_stories_collapses_syndicated_titles_and_skips_youtube():
    rs = [
        _r("https://a.com/1", "Mall West End demolished for $450 million redevelopment"),
        _r("https://b.com/2", "Mall West End demolished for planned $450 million redevelopment"),
        _r("https://youtube.com/watch?v=x", "Mall West End video"),
        _r("https://c.com/3", "Council tables data center vote"),
    ]
    groups = group_stories(rs)
    assert [(g[0]["url"], g[1]) for g in groups] == [("https://a.com/1", 2), ("https://c.com/3", 1)]


def test_first_check_reports_then_second_check_is_quiet(tmp_path):
    s = make_searcher([_r("https://a.com/1", "Council tables data center vote")])
    first = check_area(GEO, searcher=s, watch_dir=tmp_path)
    assert len(first.changes) == 1 and first.changes[0].source_url == "https://a.com/1"
    assert first.changes[0].date == "2026-11-25"
    second = check_area(GEO, searcher=s, watch_dir=tmp_path)
    assert second.changes == []
    assert (tmp_path / "west-end.json").exists()


def test_only_new_urls_are_reported(tmp_path):
    check_area(GEO, searcher=make_searcher([_r("https://a.com/1", "Old story about zoning")]), watch_dir=tmp_path)
    s = make_searcher([_r("https://a.com/1", "Old story about zoning"),
                       _r("https://b.com/2", "New grocery announced at One West End")])
    changes = check_area(GEO, searcher=s, watch_dir=tmp_path).changes
    assert [c.source_url for c in changes] == ["https://b.com/2"]


def test_filters_other_neighborhoods_undated_and_failing_searches(tmp_path):
    calls = {"n": 0}

    def flaky(query, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("rate limited")
        return {"results": [
            _r("https://x.com/1", "Buckhead tower approved", content="Buckhead only"),
            _r("https://y.com/2", "NPU map", date=None),
            _r("https://z.com/3", "West End library reopens"),
        ]}
    changes = check_area(GEO, searcher=flaky, watch_dir=tmp_path).changes
    assert [c.source_url for c in changes] == ["https://z.com/3"]


def test_queries_mention_neighborhood_and_use_recent_window(tmp_path):
    s = make_searcher([])
    check_area(GEO, searcher=s, watch_dir=tmp_path)
    assert len(s.calls) == 3
    assert all("West End" in q and kw.get("time_range") == "month" for q, kw in s.calls)
