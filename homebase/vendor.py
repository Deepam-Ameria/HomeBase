"""Vendor pivot: "I'm thinking of opening a taco place near X. Is it a good spot?"

Pipeline:
  1. Claude parses the question -> business type, search concept, place
  2. Geocode -> neighborhood / NPU (reused from the briefing backend)
  3. Nearest MARTA rail station from data/marta_stations.json (computed, not guessed)
  4. Parallel Tavily searches (tavily-list pattern): competitors + reviews, demand, footfall,
     parking, transit, risks
  5. Two parallel Claude calls (competitors+demand, site factors), then a short verdict call
  6. Competitor/site addresses geocoded into map pins
"""
from __future__ import annotations

import json
import math
import re
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Callable, Optional

from pydantic import BaseModel, Field

from homebase.agents.claude import client as claude_client
from homebase.config import CLAUDE_MODEL, DATA_DIR, cached
from homebase.geo.locate import ATL_CENTER, census_geocode, locate, photon_geocode
from homebase.models.briefing import Geo, Source
from homebase.models.vendor import (Competitor, Factor, PriceComparison, Station, Verdict, VendorPlace,
                                    VendorPlaceKind, VendorQuery, VendorReport)
from homebase.tavily.client import ATL_NEWS_DOMAINS, extract, search, search_many
from homebase.vendor_watch import watch_concept

REVIEW_DOMAINS = ["yelp.com", "theinfatuation.com", "atlanta.eater.com", "atlantamagazine.com",
                  "tripadvisor.com", "ajc.com", "whatnow.com", "atlantaeats.com", "roughdraftatlanta.com"]
Progress = Callable[[str], None]
_GENERIC = {"the", "cafe", "coffee", "grill", "kitchen", "restaurant", "tacos", "taco", "bar", "house", "shop",
            "mediterranean", "mexican", "pizza", "bakery", "atlanta", "food", "truck", "eats"}


# ---------- Claude helper (structured output, thinking off for speed) ----------

def _claude(model_cls: type[BaseModel], system: str, user: str, max_tokens: int = 6000) -> dict:
    kwargs = dict(model=CLAUDE_MODEL, max_tokens=max_tokens, system=system, output_format=model_cls,
                  messages=[{"role": "user", "content": user}])
    try:
        # Sonnet 5.5 spends most of its time thinking otherwise (see exp/speed findings).
        resp = claude_client().messages.parse(thinking={"type": "between_tools"}, **kwargs)
    except Exception as exc:  # model doesn't accept that thinking mode -> default behaviour
        if "thinking" not in str(exc).lower():
            raise
        resp = claude_client().messages.parse(**kwargs)
    if resp.parsed_output is None:
        raise RuntimeError(f"No structured output (stop_reason={resp.stop_reason})")
    return resp.parsed_output.model_dump()


# ---------- 1. Parse ----------

class _Parsed(BaseModel):
    business_type: str = Field(description="What they want to open, e.g. 'taco restaurant', 'coffee cart', 'nail salon'.")
    concept: str = Field(description="1-3 word search term for competitors, e.g. 'tacos', 'coffee', 'nail salon'.")
    place: str = Field(description="Address or Atlanta area name, as written.")
    notes: list[str] = Field(default_factory=list, description="Constraints: food truck, late-night, budget, etc.")


def parse_vendor_question(question: str) -> VendorQuery:
    data = cached("vendor-parse", {"q": question, "m": CLAUDE_MODEL}, lambda: _claude(
        _Parsed, "Extract fields from a small-business owner's question about opening in Atlanta, GA.",
        question, max_tokens=800))
    return VendorQuery(question=question, **data)


# ---------- 3. Nearest MARTA station ----------

@lru_cache(maxsize=1)
def _stations() -> list[dict]:
    path = DATA_DIR / "marta_stations.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def haversine_mi(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def nearest_station(geo: Geo, stations: Optional[list[dict]] = None) -> Optional[Station]:
    stations = _stations() if stations is None else stations
    if geo.lat is None or not stations:
        return None
    best = min(stations, key=lambda s: haversine_mi(geo.lat, geo.lon, s["lat"], s["lon"]))
    d = haversine_mi(geo.lat, geo.lon, best["lat"], best["lon"])
    # Straight-line distance x1.3 for street grid, 20 min per mile walking.
    return Station(name=best["name"], distance_mi=round(d, 2), walk_min=max(1, round(d * 1.3 * 20)),
                   lat=best["lat"], lon=best["lon"])


# ---------- 4. Searches ----------

def plan_vendor_queries(q: VendorQuery, geo: Geo) -> list[dict]:
    area = f"{geo.neighborhood or q.place} Atlanta"
    c = q.concept
    return [
        {"label": "competitors", "query": f"best {c} near {area}", "include_domains": REVIEW_DOMAINS},
        {"label": "competitors", "query": f"{c} restaurants {area} reviews"},
        {"label": "demand", "query": f"{area} residents want more restaurants {c} missing", "time_range": "year"},
        {"label": "demand", "query": f"{area} restaurant opening closing 2026", "time_range": "year"},
        {"label": "footfall", "query": f"{area} new apartments development foot traffic 2026", "time_range": "year"},
        {"label": "footfall", "query": f"{area} offices events attractions visitors Beltline"},
        {"label": "parking", "query": f"{area} parking street parking deck"},
        {"label": "transit", "query": f"{area} MARTA bus walkable"},
        {"label": "risks", "query": f"{area} construction rezoning road closure 2026",
         "include_domains": ATL_NEWS_DOMAINS, "time_range": "year"},
    ]


def _fmt(results: list[dict], labels: set[str], max_chars: int = 600) -> str:
    rows = [r for r in results if r.get("label") in labels]
    return "\n\n".join(f"[{r['label']}] {r.get('title', '')}\nURL: {r.get('url')}\n"
                       f"{(r.get('content') or '').replace(chr(10), ' ')[:max_chars]}" for r in rows)


# ---------- 5. Synthesis ----------

RULES = """Use ONLY the search results given. Cite URLs from them. Never invent names, ratings, numbers or dates.
Only include things in or within ~1 mile of the given neighborhood. Keep each sentence under 30 words."""


class _Market(BaseModel):
    competitors: list[Competitor] = Field(default_factory=list,
                                          description="Up to 6 direct competitors with address if given.")
    competition: Factor
    demand: Factor
    opportunities: list[str] = Field(default_factory=list,
                                     description="2-4 specific gaps: what reviewers/residents want that competitors lack.")


class _SitePin(BaseModel):
    name: str
    kind: VendorPlaceKind
    address: str


class _Site(BaseModel):
    transit: Factor
    footfall: Factor
    parking: Factor
    risks: Factor
    pins: list[_SitePin] = Field(default_factory=list,
                                 description="Up to 6 places with street addresses: parking decks, new apartment "
                                             "buildings, attractions, construction sites.")


def _ctx(q: VendorQuery, geo: Geo, station: Optional[Station]) -> str:
    st = f"Nearest MARTA rail: {station.name}, {station.distance_mi} mi (~{station.walk_min} min walk)" if station else ""
    return (f"Owner question: {q.question}\nBusiness: {q.business_type} (concept: {q.concept}); notes: {q.notes}\n"
            f"Location: {geo.matched_address or q.place} -> {geo.neighborhood}, NPU-{geo.npu}\n{st}\n")


def analyze_market(q, geo, station, results) -> _Market:
    user = _ctx(q, geo, station) + "\nSearch results:\n" + _fmt(results, {"competitors", "demand"})
    system = (f"You assess competition and unmet demand for a new {q.business_type} in Atlanta. {RULES}\n"
              "For competitors, copy ratings/review counts exactly as printed; summarise what reviewers praise and "
              "complain about. competition.signal: good = few direct competitors or weak ones; concern = saturated. "
              "demand.signal: good = clear evidence people want this. Factor keys must be 'competition' and 'demand'.")
    payload = {"q": q.model_dump(), "geo": geo.model_dump(), "urls": [r.get("url") for r in results], "m": CLAUDE_MODEL}
    return _Market.model_validate(cached("vendor-market", payload, lambda: _claude(_Market, system, user)))


def analyze_site(q, geo, station, results) -> _Site:
    user = _ctx(q, geo, station) + "\nSearch results:\n" + _fmt(results, {"transit", "footfall", "parking", "risks"})
    system = (f"You assess a site for a new {q.business_type} in Atlanta. {RULES}\n"
              "transit: can customers/staff reach it (use the nearest MARTA figure given). footfall: housing, offices, "
              "attractions, events bringing people. parking: availability and cost. risks: construction, rezoning, "
              "closures. signal good/ok/concern/unknown. Factor keys must match the field names.")
    payload = {"q": q.model_dump(), "geo": geo.model_dump(), "urls": [r.get("url") for r in results],
               "st": station.model_dump() if station else None, "m": CLAUDE_MODEL}
    return _Site.model_validate(cached("vendor-site", payload, lambda: _claude(_Site, system, user)))


def write_verdict(q, geo, factors: list[Factor], competitors: list[Competitor], opportunities: list[str]) -> Verdict:
    user = (_ctx(q, geo, None) + "\nFactors:\n" + json.dumps([f.model_dump(exclude={"sources"}) for f in factors]) +
            "\nCompetitors:\n" + json.dumps([c.model_dump(include={"name", "rating", "praised", "complaints"})
                                             for c in competitors]) +
            "\nOpportunities:\n" + json.dumps(opportunities))
    system = ("Give a clear verdict for a small-business owner. rating: promising / mixed / risky. "
              "headline under 12 words. summary 2-3 plain sentences naming the strongest reason and biggest risk. "
              "opportunities: keep the given ones that are specific (max 4). next_steps: 3 concrete actions. "
              "Use only the facts given.")
    payload = {"u": user, "m": CLAUDE_MODEL}
    return Verdict.model_validate(cached("vendor-verdict", payload, lambda: _claude(Verdict, system, user, 1500)))


# ---------- 5b. Deep reviews (search + extract on readable review pages) ----------

UNREADABLE = ("yelp.com", "google.com", "facebook.com", "instagram.com", "tiktok.com", "doordash.com",
              "ubereats.com", "grubhub.com")


class _Enriched(BaseModel):
    competitors: list[Competitor]
    opportunities: list[str] = Field(default_factory=list,
                                     description="2-4 specific gaps grounded in customer complaints/wishes.")


def find_review_pages(competitors: list[Competitor], area: str, per_competitor: int = 2) -> dict[str, list[str]]:
    """For each competitor, find review pages Tavily can actually read (Yelp/Google block extraction)."""
    def one(c: Competitor) -> tuple[str, list[str]]:
        urls = [c.source_url] if c.source_url and not any(d in c.source_url for d in UNREADABLE) else []
        try:
            res = search(f'"{c.name}" {area} reviews', max_results=5, exclude_domains=list(UNREADABLE))
            key = c.name.split(" - ")[0].strip().lower()  # "El Tesoro - West End" -> "el tesoro"
            urls += [r["url"] for r in res.get("results", []) if key in
                     f"{r.get('title', '')} {r.get('content', '')}".lower()]
        except Exception:
            pass
        return c.name, list(dict.fromkeys(urls))[:per_competitor]

    with ThreadPoolExecutor(max_workers=6) as pool:
        return dict(pool.map(one, competitors))


def read_reviews(pages: dict[str, list[str]]) -> list[dict]:
    """One extract call (<=20 URLs) focused on customer opinions. Failed pages are skipped."""
    urls = list(dict.fromkeys(u for us in pages.values() for u in us))[:20]
    if not urls:
        return []
    try:
        resp = extract(urls, query="customer reviews: what people love, complaints, rating, number of reviews",
                       extract_depth="advanced")
    except Exception:
        return []
    return resp.get("results", [])


def enrich_competitors(q: VendorQuery, competitors: list[Competitor], opportunities: list[str],
                       pages: list[dict]) -> _Enriched:
    text = "\n\n".join(f"URL: {p['url']}\n{(p.get('raw_content') or '')[:2500]}" for p in pages)
    user = (f"Business idea: {q.business_type}\nCurrent competitor list:\n"
            f"{json.dumps([c.model_dump() for c in competitors])}\nCurrent opportunities: {json.dumps(opportunities)}"
            f"\n\nReview pages:\n{text}")
    system = ("Update the competitor list using ONLY the review pages. For each competitor: fill rating/review_count "
              "if printed (e.g. '4.5 / 5 based on 694 Google reviews'); praised and complaints as short themes; "
              "review_quotes = up to 3 short verbatim customer quotes (under 25 words each); review_sources = URLs "
              "used. Keep competitors with no new info unchanged. Then rewrite opportunities (2-4) so each names "
              "the customer complaint or wish it is based on. Never invent quotes or numbers.")
    payload = {"c": [c.model_dump() for c in competitors], "u": [p["url"] for p in pages], "m": CLAUDE_MODEL}
    return _Enriched.model_validate(cached("vendor-enrich", payload, lambda: _claude(_Enriched, system, user, 8000)))


def deep_reviews(q: VendorQuery, geo: Geo, competitors: list[Competitor], opportunities: list[str],
                 say: Progress = lambda m: None) -> tuple[list[Competitor], list[str]]:
    if not competitors:
        return competitors, opportunities
    area = f"{geo.neighborhood or q.place} Atlanta"
    pages = find_review_pages(competitors, area)
    say(f"Reading {sum(len(v) for v in pages.values())} review pages for {len(competitors)} competitors…")
    read = read_reviews(pages)
    if not read:
        return competitors, opportunities
    e = enrich_competitors(q, competitors, opportunities, read)
    return e.competitors, e.opportunities or opportunities


# ---------- 5c. Price comparison (search snippets from menus, delivery apps, menu sites) ----------

def find_menu_prices(q: VendorQuery, geo: Geo, competitors: list[Competitor]) -> list[dict]:
    area = f"{geo.neighborhood or q.place} Atlanta"

    def one(c: Competitor) -> list[dict]:
        name = c.name.split(" - ")[0].strip()
        try:
            res = search(f"{name} {area} menu prices {q.concept}", max_results=4)
        except Exception:
            return []
        return [{**r, "competitor": c.name} for r in res.get("results", []) if "$" in (r.get("content") or "")]

    with ThreadPoolExecutor(max_workers=6) as pool:
        return [r for rows in pool.map(one, competitors[:6]) for r in rows]


def compare_prices(q: VendorQuery, geo: Geo, competitors: list[Competitor]) -> Optional[PriceComparison]:
    results = find_menu_prices(q, geo, competitors)
    if not results:
        return None
    text = "\n\n".join(f"[{r['competitor']}] URL: {r['url']}\n{(r.get('content') or '')[:700]}" for r in results)
    system = (f"Build a price comparison for a new {q.business_type} in {geo.neighborhood or q.place}, Atlanta. "
              "Pick 3-4 common items most competitors sell (e.g. 'Single taco', 'Burrito', 'Quesadilla', "
              "'Combo plate'; for coffee: 'Drip coffee', 'Latte', 'Cold brew', 'Pastry'). One row per competitor "
              "using ONLY prices printed in its results. IGNORE results for other cities or locations (e.g. a "
              "same-name restaurant elsewhere). source_type: 'delivery app' for Uber Eats/DoorDash/Grubhub "
              "(prices often higher than in-store), 'restaurant site' for its own site, 'menu site' for "
              "aggregators, 'review' for review articles. Leave price null if not found; never guess. "
              "insight: one sentence with the typical range and a suggested competitive price point.")
    payload = {"c": [c.name for c in competitors], "u": [r["url"] for r in results], "m": CLAUDE_MODEL}
    try:
        return PriceComparison.model_validate(cached("vendor-prices", payload, lambda: _claude(
            PriceComparison, system, text, 4000)))
    except Exception:  # price table is a bonus; never fail the report over it
        return None


# ---------- 5d. Recent changes (Tavily monitor, concept-relevant) ----------

def recent_changes(q: VendorQuery, geo: Geo):
    """All relevant openings/closings from the past month. A fresh baseline each run, so the report always
    lists the month's changes; 'new since last check' uses watch_concept with the persistent baseline."""
    try:
        return watch_concept(q, geo, watch_dir=Path(tempfile.mkdtemp(prefix="sitescout-watch-")))
    except Exception:
        return None


# ---------- 6. Pins ----------

def _pin(name: str, kind: str, address: Optional[str], note: Optional[str] = None,
         near: Optional[tuple[float, float]] = None) -> Optional[VendorPlace]:
    """Street address via Census; otherwise look the place up by name near the site (Photon)."""
    hit = None
    if address:
        try:
            hit = census_geocode(address if "GA" in address else f"{address}, Atlanta, GA")
        except Exception:
            hit = None
    if not hit:
        try:
            hit = photon_geocode(f"{name} {address or ''}".strip(), bias=near or ATL_CENTER)
        except Exception:
            hit = None
        key = next((w for w in re.findall(r"[a-z0-9']+", name.lower()) if len(w) > 3 and w not in _GENERIC), None)
        if hit and (not key or key not in hit["matched"].lower()):
            hit = None  # matched a different business; better no pin than a wrong one
        if hit and near and haversine_mi(near[0], near[1], hit["lat"], hit["lon"]) > 3:
            hit = None  # a same-named place across town is not this competitor
    return VendorPlace(name=name, kind=kind, lat=hit["lat"], lon=hit["lon"], note=note) if hit else None


def _sources(factors: list[Factor], competitors: list[Competitor]) -> list[Source]:
    seen: dict[str, Source] = {}
    for f in factors:
        for s in f.sources:
            seen.setdefault(s.url, s)
    for c in competitors:
        if c.source_url:
            seen.setdefault(c.source_url, Source(title=c.name, url=c.source_url))
    return list(seen.values())


# ---------- Entry point ----------

def build_vendor_report(question: str, progress: Optional[Progress] = None, *,
                        deep: bool = True, prices: bool = True, monitor: bool = True) -> VendorReport:
    """Build the report. Optional features (each adds Tavily calls, none can fail the report):

    deep:    read competitor review pages (Tavily search + extract) -> ratings, complaints, quotes  (+~15 s)
    prices:  menu price comparison across competitors (Tavily search per competitor)              (+~0 s, runs in parallel)
    monitor: concept-relevant openings/closings from the past month (Tavily monitor pattern)       (+~0 s, runs in parallel)

    A disabled feature leaves its field at its default (competitors unenriched, price_comparison=None,
    recent_changes=None), so the frontend can hide that section when the field is empty.
    """
    say = progress or (lambda m: None)
    say("Understanding your business idea…")
    q = parse_vendor_question(question)

    say(f"Locating {q.place}…")
    geo = locate(q.place)
    station = nearest_station(geo)

    say(f"Searching competitors, reviews, foot traffic and parking around {geo.neighborhood or q.place}…")
    with ThreadPoolExecutor(max_workers=1) as watch_pool:
        fw = watch_pool.submit(recent_changes, q, geo) if monitor else None
        results = search_many(plan_vendor_queries(q, geo), max_workers=9)
    changes = fw.result() if fw else None

    say(f"Reading {len(results)} sources…")
    with ThreadPoolExecutor(max_workers=2) as pool:
        fm, fs = pool.submit(analyze_market, q, geo, station, results), pool.submit(analyze_site, q, geo, station, results)
        market, site = fm.result(), fs.result()

    factors = [site.transit, market.competition, market.demand, site.footfall, site.parking, site.risks]
    competitors, opportunities = market.competitors, market.opportunities
    if prices or deep:
        say(" and ".join(x for x, on in (("Comparing menu prices", prices), ("reading competitor reviews", deep)) if on) + "…")
    with ThreadPoolExecutor(max_workers=2) as pool:
        fp = pool.submit(compare_prices, q, geo, competitors) if prices else None
        if deep:
            competitors, opportunities = deep_reviews(q, geo, competitors, opportunities, say)
        price_table = fp.result() if fp else None

    say("Writing the verdict and mapping competitors…")
    with ThreadPoolExecutor(max_workers=8) as pool:
        fv = pool.submit(write_verdict, q, geo, factors, competitors, opportunities)
        near = (geo.lat, geo.lon) if geo.lat is not None else None
        comp_pins = pool.map(lambda c: _pin(c.name, "competitor", c.address,
                                            f"{c.rating} stars" if c.rating else None, near), competitors)
        site_pins = pool.map(lambda p: _pin(p.name, p.kind, p.address, near=near), site.pins)
        verdict = fv.result()
        pins = [p for p in list(comp_pins) + list(site_pins) if p]

    places: list[VendorPlace] = []
    if geo.lat is not None:
        places.append(VendorPlace(name=f"Your spot: {geo.matched_address or q.place}", kind="site",
                                  lat=geo.lat, lon=geo.lon))
    if station:
        places.append(VendorPlace(name=f"{station.name} MARTA", kind="transit", lat=station.lat, lon=station.lon,
                                  note=f"{station.walk_min} min walk"))
    places += pins

    return VendorReport(query=q, geo=geo, verdict=verdict, factors=factors, competitors=competitors, price_comparison=price_table,
                        recent_changes=changes,
                        nearest_station=station, places=places, sources=_sources(factors, competitors),
                        generated_at=datetime.now().isoformat(timespec="seconds"))
