from homebase import briefing as hb
from homebase.agents.claude import LLMBriefing, ParsedQuestion
from homebase.models.briefing import Briefing, Geo


def test_plan_queries_neighborhood_everywhere_and_dedupes():
    geo = Geo(neighborhood="West End", npu="T")
    qs = hb.plan_queries(geo, ["groceries", "transit", "groceries"])
    assert all("West End" in q["query"] for q in qs)
    labels = [q["label"] for q in qs]
    assert labels.count("groceries") == 1 and labels.count("transit") == 1
    assert any("NPU-T" in q["query"] for q in qs)


FAKE_LLM = {
    "short_version": {"text": "Summary.", "highlights": ["x"], "source_count": 99},
    "timeline": [
        {"date": None, "status": "planned", "title": "Undated", "summary": "s", "source_url": "https://a.com/1"},
        {"date": "2026-05-01", "status": "decided", "title": "Later", "summary": "s", "source_url": "https://b.com/2"},
        {"date": "2026-01-01", "status": "funded", "title": "Earlier", "summary": "s", "source_url": "https://a.com/1"},
    ],
    "gaps": [{"category": "groceries", "label": "No grocery", "description": "d", "city_status": "not_planned",
              "sources": [{"title": "A", "url": "https://a.com/1"}, {"title": "C", "url": "https://c.com/3"}]}],
    "associations": [{"name": "WE Assoc", "type": "association"}],
    "places_to_map": [{"name": "Clinic", "kind": "healthcare", "address": "1 Main St"},
                      {"name": "Lost", "kind": "grocery", "address": "nowhere"}],
}


def test_build_briefing_end_to_end(monkeypatch):
    geo = Geo(lat=33.7373, lon=-84.4140, neighborhood="West End", npu="T", council_district="4",
              matched_address="123 FAKE ST")
    monkeypatch.setattr(hb, "parse_question",
                        lambda q: ParsedQuestion(place="West End", situation=["kids"], concerns=["groceries"]))
    monkeypatch.setattr(hb, "locate", lambda p: geo.model_copy())
    monkeypatch.setattr(hb, "search_many", lambda qs: [{"url": "https://a.com/1", "title": "A"}])
    monkeypatch.setattr(hb, "write_briefing", lambda *a: LLMBriefing.model_validate(FAKE_LLM))
    monkeypatch.setattr(hb, "census_geocode",
                        lambda addr: {"lat": 33.74, "lon": -84.41, "matched": addr} if "Main" in addr else None)
    msgs = []

    b = hb.build_briefing("What's happening in West End?", progress=msgs.append)

    b = Briefing.model_validate(b.model_dump())
    assert msgs
    assert b.places[0].kind == "home"
    assert [p.name for p in b.places[1:]] == ["Clinic"]
    assert [t.title for t in b.timeline] == ["Earlier", "Later", "Undated"]
    cited = {s.url for g in b.gaps for s in g.sources} | {t.source_url for t in b.timeline if t.source_url}
    assert b.short_version.source_count == len(cited) == 3
    assert len(b.sources) == 3
    assert b.voice.associations[0].name == "WE Assoc"
    assert b.query.address == "123 FAKE ST"
    assert b.watch.last_checked
