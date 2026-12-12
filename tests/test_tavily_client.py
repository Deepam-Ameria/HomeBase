import pytest

from homebase.tavily import client as tc
from homebase.tavily.client import dedupe_results, diff_results, independent_domains, search_many


@pytest.fixture(autouse=True)
def no_real_client(monkeypatch):
    def boom():
        raise AssertionError("real Tavily client must not be used")
    monkeypatch.setattr(tc, "client", boom)


def test_dedupe_dup_url():
    out = dedupe_results([{"url": "a", "title": "A", "score": 0.1}, {"url": "a", "title": "A2", "score": 0.9}])
    assert len(out) == 1 and out[0]["score"] == 0.9


def test_dedupe_dup_title_keeps_higher_score():
    out = dedupe_results([
        {"url": "a", "title": "Press Release", "score": 0.2},
        {"url": "b", "title": " press release ", "score": 0.8},
        {"url": "c", "title": "Other", "score": 0.5},
        {"title": "no url"},
    ])
    assert [r["url"] for r in out] == ["b", "c"]


def test_independent_domains_strips_www():
    rs = [{"url": "https://www.ajc.com/x"}, {"url": "https://ajc.com/y"}, {"url": "https://beltline.org/z"}, {}]
    assert independent_domains(rs) == 2


def test_diff_results():
    assert diff_results([{"url": "a"}], [{"url": "a"}, {"url": "b"}]) == [{"url": "b"}]


def test_search_many(monkeypatch):
    seen_kwargs = {}

    def fake_search(query, **kw):
        seen_kwargs[query] = kw
        if query == "bad":
            raise RuntimeError("boom")
        if query == "q1":
            return {"results": [{"url": "u1", "title": "T1", "score": 0.5},
                                {"url": "shared", "title": "S", "score": 0.4}]}
        return {"results": [{"url": "shared", "title": "S", "score": 0.9}]}

    monkeypatch.setattr(tc, "search", fake_search)
    out = search_many([
        {"label": "groceries", "query": "q1", "time_range": "year"},
        {"label": "parks", "query": "q2"},
        {"label": "x", "query": "bad"},
    ])
    by_url = {r["url"]: r for r in out}
    assert set(by_url) == {"u1", "shared"}
    assert by_url["u1"]["label"] == "groceries"
    assert by_url["shared"]["label"] == "parks" and by_url["shared"]["score"] == 0.9
    assert all("error" not in r for r in out)
    assert seen_kwargs["q1"] == {"time_range": "year"}
