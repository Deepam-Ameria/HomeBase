"""Frontend enrichment on top of a Briefing dict (all calls cached via homebase.config.cached):

- nearby_pois(lat, lon): healthcare / schools / groceries / transit from OpenStreetMap (Overpass API, free, no key)
- locate_timeline(briefing): where each timeline event happens -> point (geocoded) or neighborhood polygon
- gap_contacts(briefing): tavily-entity pattern -> officials and departments to contact for each gap
"""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from typing import Literal, Optional

import requests
from pydantic import BaseModel, Field

from homebase.agents.claude import _tool_call
from homebase.config import DATA_DIR, USER_AGENT, cached
from homebase.geo.locate import census_geocode, nominatim_geocode
from homebase.tavily.client import ATL_GOV_DOMAINS, search

OVERPASS_URLS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
                 "https://overpass.private.coffee/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]
ATL311 = {"name": "ATL311", "role": "City of Atlanta service requests and information",
          "phone": "404-546-0311", "email": None, "url": "https://www.atl311.com/"}

# ---------------------------------------------------------------- 1. map layers from OpenStreetMap
LAYER_TAGS = {
    "healthcare": ['nwr["amenity"~"^(hospital|clinic|doctors|pharmacy)$"]', 'nwr["healthcare"~"^(centre|clinic|hospital)$"]'],
    "schools": ['nwr["amenity"~"^(school|kindergarten|childcare)$"]'],
    "groceries": ['nwr["shop"~"^(supermarket|greengrocer)$"]'],
    "transit": ['nwr["railway"="station"]', 'nwr["public_transport"="station"]'],
}


def nearby_pois(lat: float, lon: float, radius_m: int = 1600) -> dict[str, list[dict]]:
    def call():
        parts = "".join(f"{tag}(around:{radius_m},{lat},{lon});" for tags in LAYER_TAGS.values() for tag in tags)
        last = None
        for url in OVERPASS_URLS:  # the main server is often at capacity; fall through mirrors
            try:
                r = requests.post(url, data={"data": f"[out:json][timeout:25];({parts});out center tags;"},
                                  headers={"User-Agent": USER_AGENT}, timeout=30)
                r.raise_for_status()
                return r.json()["elements"]
            except Exception as ex:
                last = ex
        raise RuntimeError(f"all Overpass servers failed: {last}")

    try:
        elements = cached("overpass", {"lat": round(lat, 4), "lon": round(lon, 4), "r": radius_m}, call)
    except Exception:
        return {k: [] for k in LAYER_TAGS}

    out: dict[str, list[dict]] = {k: [] for k in LAYER_TAGS}
    seen = set()
    for el in elements:
        t = el.get("tags", {})
        name = t.get("name")
        y, x = el.get("lat") or el.get("center", {}).get("lat"), el.get("lon") or el.get("center", {}).get("lon")
        if not name or y is None or (name, round(y, 3)) in seen:
            continue
        seen.add((name, round(y, 3)))
        amen = t.get("amenity") or t.get("healthcare") or t.get("shop") or t.get("railway") or ""
        layer = ("healthcare" if amen in {"hospital", "clinic", "doctors", "pharmacy", "centre"} else
                 "schools" if amen in {"school", "kindergarten", "childcare"} else
                 "groceries" if amen in {"supermarket", "greengrocer"} else "transit")
        out[layer].append({"name": name, "type": amen.replace("_", " "), "lat": y, "lon": x,
                           "phone": t.get("phone") or t.get("contact:phone"),
                           "url": t.get("website") or t.get("contact:website")})
    return out


# ---------------------------------------------------------------- 2. where timeline events happen
@lru_cache(maxsize=1)
def neighborhood_shapes() -> dict[str, dict]:
    g = json.loads((DATA_DIR / "atlanta_neighborhoods.geojson").read_text(encoding="utf-8"))
    return {f["properties"]["NAME"].lower(): f for f in g["features"]}


class EventPlace(BaseModel):
    index: int
    scope: Literal["site", "neighborhood", "citywide"] = Field(
        description="site = a specific building/street/parcel; neighborhood = applies to a whole Atlanta "
                    "neighborhood; citywide = no single place")
    place: Optional[str] = Field(None, description="For site: a geocodable street address or landmark + 'Atlanta, GA'. "
                                                   "For neighborhood: the official neighborhood name.")


class EventPlaces(BaseModel):
    events: list[EventPlace]


def locate_timeline(b: dict) -> list[Optional[dict]]:
    """Returns one item per timeline event: {kind: 'point', lat, lon} | {kind: 'area', geojson} | None."""
    events = b.get("timeline", [])
    if not events:
        return []
    hood = (b.get("geo") or {}).get("neighborhood") or ""
    listing = "\n".join(f"{i}. {e.get('title')}: {e.get('summary')}" for i, e in enumerate(events))

    def ask():
        return _tool_call("locate_events", "Say where each event physically happens.", EventPlaces,
                          system="You map Atlanta civic news to locations. Use only places named or clearly implied "
                                 "in the text. Do not invent addresses.",
                          user=f"Neighborhood of the user: {hood}\nEvents:\n{listing}", max_tokens=1500)

    try:
        placed = cached("locate_events", {"hood": hood, "events": listing}, ask)["events"]
    except Exception:
        placed = []

    out: list[Optional[dict]] = [None] * len(events)

    def resolve(p: dict) -> tuple[int, Optional[dict]]:
        i, scope, place = p["index"], p["scope"], (p.get("place") or "").strip()
        if not 0 <= i < len(events) or not place or scope == "citywide":
            return i, None
        if scope == "neighborhood":
            f = neighborhood_shapes().get(place.lower().replace(" neighborhood", ""))
            return i, ({"kind": "area", "geojson": f, "label": f["properties"]["NAME"]} if f else None)
        hit = None
        try:
            hit = census_geocode(place if "GA" in place else f"{place}, Atlanta, GA")
        except Exception:
            pass
        return i, ({"kind": "point", "lat": float(hit["lat"]), "lon": float(hit["lon"]), "label": place} if hit
                   else {"retry": place})

    with ThreadPoolExecutor(max_workers=6) as pool:
        resolved = list(pool.map(resolve, placed))
    nominatim_seen: dict[str, Optional[dict]] = {}
    home = neighborhood_shapes().get(hood.lower())
    for i, loc in resolved:
        if not 0 <= i < len(out):
            continue
        if loc and "retry" in loc:  # landmark, not a street address: Nominatim, sequential (1 req/s policy)
            place = loc["retry"]
            if place not in nominatim_seen:
                try:
                    if nominatim_seen:
                        time.sleep(1.1)
                    nominatim_seen[place] = nominatim_geocode(place.replace(", GA", ""))
                except Exception:
                    nominatim_seen[place] = None
            hit = nominatim_seen[place]
            loc = ({"kind": "point", "lat": float(hit["lat"]), "lon": float(hit["lon"]), "label": place} if hit
                   else {"kind": "area", "geojson": home, "label": f"{home['properties']['NAME']} (approx.)"} if home
                   else None)
        out[i] = loc
    return out


# ---------------------------------------------------------------- 3. who to contact for each gap (tavily-entity)
class Contact(BaseModel):
    name: str = Field(description="Person or office name, exactly as in the sources")
    role: str = Field(description="Title and department, e.g. 'Commissioner, Department of City Planning'")
    phone: Optional[str] = None
    email: Optional[str] = None
    url: Optional[str] = Field(None, description="Official page for this person or office")
    why: str = Field(description="One short line: why this contact handles this gap")


class GapContacts(BaseModel):
    index: int
    contacts: list[Contact] = Field(default_factory=list, description="Up to 3, most responsible first")


class AllGapContacts(BaseModel):
    gaps: list[GapContacts]


def gap_contacts(b: dict) -> list[list[dict]]:
    gaps = b.get("gaps", [])
    if not gaps:
        return []
    hood = (b.get("geo") or {}).get("neighborhood") or "Atlanta"

    def find(g: dict) -> list[dict]:
        q = f"Atlanta {g.get('category')} department contact phone email who handles {g.get('label')}"
        try:
            return search(q, include_domains=ATL_GOV_DOMAINS, max_results=5).get("results", [])
        except Exception:
            return []

    with ThreadPoolExecutor(max_workers=6) as pool:
        evidence = list(pool.map(find, gaps))
    text = "\n\n".join(
        f"GAP {i}: {g.get('label')} ({g.get('category')}). City action: {g.get('city_action')}. "
        f"Orgs: {', '.join(o.get('name', '') for o in g.get('orgs', []))}\n"
        + "\n".join(f"- {r.get('title')} | {r.get('url')}\n  {(r.get('content') or '')[:600]}" for r in ev)
        for i, (g, ev) in enumerate(zip(gaps, evidence)))

    def ask():
        return _tool_call(
            "gap_contacts", "For each gap, list the government officials or departments a resident should contact.",
            AllGapContacts,
            system="You build a contact directory for Atlanta residents. Only use names, phone numbers, emails "
                   "and URLs that appear in the evidence. Never invent contact details; leave a field null "
                   "if it is not in the evidence. Prefer the specific responsible department over general pages.",
            user=f"Neighborhood: {hood}\n\n{text}", max_tokens=3000)

    try:
        result = cached("gap_contacts", {"hood": hood, "text": text}, ask)["gaps"]
    except Exception:
        result = []
    by_index = {r["index"]: r["contacts"] for r in result}
    return [by_index.get(i, []) for i in range(len(gaps))]


def enrich(b: dict) -> dict:
    """Run all enrichment in parallel. Each part fails soft (empty) so the page always renders."""
    geo = b.get("geo") or {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        f_pois = pool.submit(nearby_pois, geo["lat"], geo["lon"]) if geo.get("lat") else None
        f_tl = pool.submit(locate_timeline, b)
        f_gc = pool.submit(gap_contacts, b)
        return {"pois": f_pois.result() if f_pois else {},
                "timeline_locations": f_tl.result(),
                "gap_contacts": f_gc.result()}
