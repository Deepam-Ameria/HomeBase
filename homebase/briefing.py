"""build_briefing(question) -> Briefing. The one function the frontend calls.

Pipeline:
  1. Claude parses the question (place, situation, concerns)
  2. Geocode -> neighborhood, NPU, council district (official city GIS files)
  3. Parallel Tavily searches (tavily-list pattern): one per concern + timeline + associations
  4. Claude writes short version, timeline, gaps, associations, places (cited, structured)
  5. Voice from local official data; places geocoded for map pins
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Callable, Optional

from homebase.agents.claude import parse_question, write_briefing
from homebase.geo.locate import census_geocode, locate
from homebase.models.briefing import Briefing, Geo, Place, Query, Source, Watch
from homebase.tavily.client import ATL_GOV_DOMAINS, ATL_NEWS_DOMAINS, search_many
from homebase.voice import build_voice
from homebase.watch import check_area

CONCERN_QUERIES = {
    "property_tax": "property tax increase relief homestead exemption senior legacy homeowner",
    "rent": "rent increase affordable apartments renters",
    "eviction": "eviction tenant help legal aid renters rights",
    "home_repair": "home repair grant program owner-occupied seniors",
    "anti_displacement": "anti-displacement program legacy residents gentrification",
    "groceries": "grocery store food desert",
    "healthcare": "health clinic hospital primary care",
    "pharmacy": "pharmacy closing opening",
    "childcare": "childcare daycare early learning",
    "schools": "school APS new school closure",
    "transit": "MARTA bus transit sidewalk",
    "parks": "park greenspace Beltline trail",
    "safety": "public safety crime community",
    "development": "development new apartments retail redevelopment",
    "zoning": "rezoning zoning committee NPU vote",
    "flooding": "flooding stormwater sewer",
}

Progress = Callable[[str], None]


def plan_queries(geo: Geo, concerns: list[str]) -> list[dict]:
    """Build the search list. Neighborhood name goes in every query to stop drift to other areas."""
    area = f"{geo.neighborhood or ''} Atlanta".strip()
    npu = f"NPU-{geo.npu}" if geo.npu else ""
    queries = []
    for c in dict.fromkeys(concerns):  # dedupe, keep order
        terms = CONCERN_QUERIES.get(c, c)
        queries.append({"label": c, "query": f"{area} {terms}", "time_range": "year"})
    queries += [
        {"label": "timeline", "query": f"{area} {npu} council vote rezoning development 2026",
         "include_domains": ATL_NEWS_DOMAINS, "time_range": "year"},
        {"label": "timeline", "query": f"{area} {npu} city of Atlanta plan project funded",
         "include_domains": ATL_GOV_DOMAINS},
        {"label": "associations", "query": f"{area} neighborhood association community organization"},
        {"label": "anti_displacement", "query": f"{area} anti-displacement tax fund property tax relief legacy residents"},
        {"label": "anti_displacement", "query": f"{area} anti-displacement program homeowners renters eligibility apply",
         "include_domains": ATL_GOV_DOMAINS + ["westsidefuturefund.org", "atlantalegalaid.org", "atlantahousing.org",
                                               "fultonassessor.org", "beltline.org"]},
    ]
    return queries


def _geocode_places(places_to_map, home: Geo) -> list[Place]:
    pins: list[Place] = []
    if home.lat is not None:
        pins.append(Place(name=f"Your search: {home.matched_address or home.neighborhood}", kind="home",
                          lat=home.lat, lon=home.lon))

    def one(p):
        try:
            hit = census_geocode(p.address if "GA" in p.address else f"{p.address}, Atlanta, GA")
        except Exception:
            hit = None
        return Place(name=p.name, kind=p.kind, lat=hit["lat"], lon=hit["lon"]) if hit else None

    with ThreadPoolExecutor(max_workers=6) as pool:
        pins += [p for p in pool.map(one, places_to_map) if p]
    return pins


def _collect_sources(llm) -> list[Source]:
    seen: dict[str, Source] = {}
    for g in llm.gaps:
        for s in g.sources:
            seen.setdefault(s.url, Source(title=s.title, url=s.url))
    for t in llm.timeline:
        if t.source_url:
            seen.setdefault(t.source_url, Source(title=t.source_title or t.title, url=t.source_url))
    return list(seen.values())


def _safe_watch(geo: Geo) -> Watch:
    try:
        return check_area(geo)
    except Exception:  # watching is a bonus; never fail the briefing over it
        return Watch(last_checked=datetime.now().isoformat(timespec="seconds"))


def build_briefing(question: str, progress: Optional[Progress] = None) -> Briefing:
    say = progress or (lambda msg: None)

    say("Understanding your question…")
    parsed = parse_question(question)

    say(f"Locating {parsed.place}…")
    geo = locate(parsed.place)

    say("Searching city sources and local news…")
    with ThreadPoolExecutor(max_workers=2) as pool:
        watch_future = pool.submit(_safe_watch, geo)
        results = search_many(plan_queries(geo, parsed.concerns))
        watch = watch_future.result()

    say(f"Reading {len(results)} sources and writing your briefing…")
    llm = write_briefing(question, geo, parsed, results)

    say("Mapping places and finding who to contact…")
    places = _geocode_places(llm.places_to_map, geo)
    voice = build_voice(geo)
    voice.associations = llm.associations

    sources = _collect_sources(llm)
    short = llm.short_version
    short.source_count = len(sources)

    return Briefing(
        query=Query(question=question, address=geo.matched_address or parsed.place, situation=parsed.situation),
        geo=geo,
        short_version=short,
        timeline=sorted(llm.timeline, key=lambda t: t.date or "9999"),
        gaps=llm.gaps,
        voice=voice,
        places=places,
        watch=watch,
        sources=sources,
    )
